#!/usr/bin/env python3

import argparse
import csv
import json
import os
import time
import getpass
import urllib.request
import urllib.error
import urllib.parse

from datetime import datetime
from pathlib import Path

from export_users import (
    credentials,
    collect,
    write_csv,
    ExportError,
)

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"

BOT_API = "https://botapi.messenger.yandex.net/bot/v1/chats/"
BATCH_SIZE = 500
TIMEOUT = 60


class BotError(Exception):
    pass


def get_bot_token():
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(
            encoding="utf-8-sig"
        ).splitlines():

            key, sep, value = line.partition("=")

            if sep and key.strip() == "BOT_TOKEN":
                token = value.strip().strip("\"'")

                if token:
                    return token

    return getpass.getpass(
        "Введите токен бота: "
    ).strip()


def bot_request(token, method, params=None, payload=None):
    url = BOT_API + method + "/"

    if params:
        url += "?" + urllib.parse.urlencode(params)

    data = None

    if payload is not None:
        data = json.dumps(
            payload,
            ensure_ascii=False
        ).encode("utf-8")

    request = urllib.request.Request(
        url,
        data=data,
        headers={
            "Authorization": f"OAuth {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST" if data is not None else "GET",
    )

    for attempt in range(4):
        try:
            with urllib.request.urlopen(
                request,
                timeout=TIMEOUT
            ) as response:
                result = json.load(response)

        except urllib.error.HTTPError as error:
            body = error.read().decode(
                "utf-8",
                errors="replace"
            )

            if error.code == 429 and attempt < 3:
                delay = 2 ** (attempt + 1)

                retry_after = error.headers.get(
                    "Retry-After", ""
                )

                if retry_after.isdigit():
                    delay = max(delay, int(retry_after))

                print(f"HTTP 429. Повтор через {delay} сек.")
                time.sleep(delay)
                continue

            try:
                description = json.loads(body).get(
                    "description", ""
                )
            except (ValueError, AttributeError):
                description = ""

            if payload is not None and error.code >= 500:
                raise BotError(
                    f"HTTP {error.code}: результат POST "
                    "не подтверждён. Проверьте состав чата."
                ) from None

            raise BotError(
                f"HTTP {error.code}: {description}"
            ) from None

        except (urllib.error.URLError, OSError, ValueError):
            if payload is None and attempt < 3:
                time.sleep(2 ** attempt)
                continue

            raise BotError(
                "Ответ API не получен или некорректен. "
                "Результат операции не подтверждён."
            ) from None

        if not isinstance(result, dict):
            raise BotError("Неожиданный формат ответа API.")

        if result.get("ok") is not True:
            raise BotError(
                result.get("description", "Ошибка Bot API")
            )

        return result

    raise BotError("Превышено количество попыток.")


def get_chat_info(token, chat_id):
    response = bot_request(
        token,
        "getChat",
        params={"chat_id": chat_id},
    )

    data = response.get("data")

    if not isinstance(data, dict):
        raise BotError("Некорректные данные чата.")

    return data


def get_existing_members(token, chat_id):
    existing = set()
    seen_offsets = set()
    offset = None

    while True:
        params = {
            "chat_id": chat_id,
            "limit": 1000,
        }

        if offset:
            params["offset"] = offset

        response = bot_request(
            token,
            "getMembers",
            params=params,
        )

        members = response.get("data")

        if not isinstance(members, list):
            raise BotError("Некорректный список участников.")

        if not members:
            break

        for member in members:
            login = member.get("login")

            if login:
                normalized = normalize_login(login)
                existing.add(normalized)

            elif member.get("is_bot") is not True:
                raise BotError(
                    "Обнаружен участник без логина. "
                    "Безопасное сравнение невозможно."
                )

        offset = members[-1].get("guid")

        if not offset or offset in seen_offsets:
            raise BotError(
                "Ошибка пагинации участников чата."
            )

        seen_offsets.add(offset)

    return existing


def normalize_login(login):
    login = login.strip().casefold()

    if login and "@" not in login:
        login += "@yandex.ru"

    return login


def collect_logins(rows):
    logins = set()
    skipped = 0

    for row in rows:
        email = str(row.get("email") or "").strip()

        if (
            row.get("isRobot") is True
            or row.get("isDismissed") is True
            or row.get("isEnabled") is False
        ):
            skipped += 1
            continue

        if (
            email.count("@") != 1
            or not all(email.split("@"))
            or any(c.isspace() for c in email)
        ):
            skipped += 1
            continue

        logins.add(normalize_login(email))

    return sorted(logins), skipped


def update_members(token, chat_id, role, logins):
    payload = {
        "chat_id": chat_id,
        role: [
            {"login": login}
            for login in logins
        ],
        "send_members_updated_notifications": False,
    }

    return bot_request(
        token,
        "updateMembers",
        payload=payload,
    )


def add_to_messenger(rows, org):
    print("\n" + "=" * 50)
    print("Яндекс Мессенджер")
    print("=" * 50)

    print("0 — Завершить работу")
    print("1 — Добавить пользователей")

    if input("Выберите действие: ").strip() != "1":
        return 0

    chat_id = urllib.parse.unquote(
        input("Введите chat_id: ").strip()
    )

    if not chat_id:
        raise BotError("chat_id не указан.")

    print("\n1 — members (участники чата)")
    print("2 — subscribers (подписчики канала)")

    choice = input("Выберите тип: ").strip()

    roles = {
        "1": "members",
        "2": "subscribers",
    }

    if choice not in roles:
        raise BotError("Некорректный тип операции.")

    role = roles[choice]
    bot_token = get_bot_token()

    if not bot_token or any(
        c.isspace() for c in bot_token
    ):
        raise BotError("Некорректный токен бота.")

    print("\nПроверяю целевой чат...")

    chat = get_chat_info(bot_token, chat_id)

    expected_type = (
        "group" if role == "members" else "channel"
    )

    if chat.get("type") != expected_type:
        raise BotError(
            f"Тип объекта: {chat.get('type')}. "
            f"Для операции {role} требуется "
            f"{expected_type}."
        )

    print("Получаю существующих участников...")

    existing = get_existing_members(
        bot_token,
        chat_id
    )

    logins, skipped = collect_logins(rows)

    pending = [
        login for login in logins
        if login not in existing
    ]

    already_added = len(logins) - len(pending)

    print("\n" + "=" * 50)
    print(f"Организация: {org}")
    print(f"Название: {chat.get('name', '')}")
    print(f"Chat ID: {chat_id}")
    print(f"Операция: {role}")
    print(f"Всего выгружено: {len(rows)}")
    print(f"Пропущено при фильтрации: {skipped}")
    print(f"Уникальных логинов: {len(logins)}")
    print(f"Уже состоят в чате: {already_added}")
    print(f"Будет добавлено: {len(pending)}")
    print("=" * 50)

    if not pending:
        print("Нет новых пользователей для добавления.")
        return 0

    print("\n0 — Отмена")
    print("1 — Тест: добавить одного пользователя")
    print("2 — Добавить всех")

    mode = input("Режим работы: ").strip()

    if mode == "0":
        return 0

    if mode == "1":
        pending = pending[:1]

        print(f"Тестовый пользователь: {pending[0]}")

    elif mode != "2":
        raise BotError("Некорректный режим работы.")

    confirm = input(
        f"Добавить {len(pending)} пользователей? "
        "Введите YES: "
    ).strip()

    if confirm != "YES":
        print("Операция отменена.")
        return 0

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    report = BASE_DIR / (
        f"messenger_result_{org}_{timestamp}.csv"
    )

    total_batches = (
        len(pending) + BATCH_SIZE - 1
    ) // BATCH_SIZE

    success = 0
    unconfirmed = 0
    not_sent = 0

    with os.fdopen(
        os.open(
            report,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o600
        ),
        "w",
        encoding="utf-8-sig",
        newline=""
    ) as stream:

        writer = csv.writer(stream, delimiter=";")

        writer.writerow([
            "login",
            "chat_id",
            "role",
            "status",
            "error",
        ])

        stream.flush()

        for start in range(0, len(pending), BATCH_SIZE):
            batch = pending[start:start + BATCH_SIZE]
            batch_number = start // BATCH_SIZE + 1

            print(
                f"\nПакет {batch_number}/{total_batches}: "
                f"{len(batch)} пользователей"
            )

            try:
                update_members(
                    bot_token,
                    chat_id,
                    role,
                    batch,
                )

            except (BotError, KeyboardInterrupt) as error:
                message = str(error) or "Прервано оператором"

                print(f"Операция остановлена: {message}")

                unconfirmed += len(batch)

                for login in batch:
                    writer.writerow([
                        login,
                        chat_id,
                        role,
                        "UNCONFIRMED",
                        message,
                    ])

                remaining = pending[start + len(batch):]
                not_sent = len(remaining)

                for login in remaining:
                    writer.writerow([
                        login,
                        chat_id,
                        role,
                        "NOT_SENT",
                        "",
                    ])

                stream.flush()
                break

            else:
                success += len(batch)

                for login in batch:
                    writer.writerow([
                        login,
                        chat_id,
                        role,
                        "SUCCESS",
                        "",
                    ])

                stream.flush()
                print(f"Успешно: {len(batch)}")

    print("\n" + "=" * 50)
    print("Результат операции")
    print(f"Успешно: {success}")
    print(f"Не подтверждено: {unconfirmed}")
    print(f"Не отправлено: {not_sent}")
    print(f"Отчёт: {report}")
    print("=" * 50)

    return 1 if unconfirmed or not_sent else 0


def main():
    parser = argparse.ArgumentParser(
        description="Яндекс 360: экспорт пользователей и Мессенджер"
    )

    parser.add_argument(
        "--export-only",
        action="store_true",
        help="Только выгрузка пользователей в CSV",
    )

    args = parser.parse_args()

    try:
        token, org = credentials(
            ENV_FILE,
            "dotenv"
        )

        print(f"Организация: {org}")
        print("Получаю пользователей Яндекс 360...")

        rows = collect(
            token,
            org,
            per_page=1000,
            timeout=30,
            retries=3,
        )

        timestamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S_%f"
        )

        output = BASE_DIR / (
            f"users_{org}_{timestamp}.csv"
        )

        write_csv(output, rows, ";")

        print(f"Получено пользователей: {len(rows)}")
        print(f"CSV сохранён: {output}")

        if args.export_only:
            return 0

        return add_to_messenger(rows, org)

    except (ExportError, BotError) as error:
        print(f"\nОшибка: {error}")
        return 1

    except KeyboardInterrupt:
        print("\nОперация прервана.")
        return 130

    except EOFError:
        print("\nВвод завершён. Операция отменена.")
        return 1

    except OSError as error:
        print(f"\nОшибка файловой системы: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
