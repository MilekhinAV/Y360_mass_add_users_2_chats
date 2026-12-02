# Y360_mass_add_users3Telemost

Массовое добавление сотрудников организации Яндекс 360 в чаты и каналы Яндекс Мессенджера через Bot API. Скрипт сначала выгружает пользователей в CSV, затем по выбору администратора добавляет их в чат (`members`) или канал (`subscribers`). Это не инструмент управления видеоконференциями Телемоста.

## Требования

- Python 3.10+ (macOS, Linux, Windows). Сторонние Python-библиотеки не нужны.
- OAuth-токен администратора Яндекс 360 с разрешением `directory:read_users`, идентификатор организации (ORG_ID).
- Отдельный токен бота Яндекс Мессенджера. Добавьте бота в целевой чат/канал и предоставьте права управления участниками.
- Для получения идентификатора чата из терминала: curl и, опционально, jq.

## Установка

```bash
git clone https://github.com/MilekhinAV/Y360_mass_add_users3Telemost.git
cd Y360_mass_add_users3Telemost
```

Создайте локальный файл настроек через интерактивный помощник (токены не отображаются при вводе):

```bash
python3 setup_env.py
```

В Windows PowerShell используйте `py -3 setup_env.py` (или `python setup_env.py`). Скрипт не перезаписывает существующий .env. Для изменения настроек отредактируйте его локально. Поля: ORG_ID, OAUTH_TOKEN, BOT_TOKEN. Не публикуйте .env, токены и CSV с персональными данными.

## Как получить chat_id чата или канала

Добавьте бота в нужный чат или канал. Выполните запрос списка чатов бота. В macOS/Linux (Bash/Zsh) токен можно загрузить из созданного скриптом .env:

```bash
BOT_TOKEN="$(sed -n 's/^BOT_TOKEN=//p' .env)"
curl -sS -H "Authorization: OAuth ${BOT_TOKEN}" 'https://botapi.messenger.yandex.net/bot/v1/chats/get/' | jq .
unset BOT_TOKEN
```

Windows PowerShell:

```powershell
$botToken = ((Get-Content .env | Where-Object { $_ -match '^BOT_TOKEN=' }) -replace '^BOT_TOKEN=', '')
curl.exe -sS -H "Authorization: OAuth $botToken" "https://botapi.messenger.yandex.net/bot/v1/chats/get/" | jq .
Remove-Variable botToken
```

Найдите нужный чат или канал по названию в JSON-ответе и скопируйте его идентификатор целиком. Если объект отсутствует, проверьте, что бот добавлен и использован правильный токен. Не путайте токен бота с OAuth-токеном Directory API.

### Установка jq

Проверка: `jq --version`.

- macOS (Homebrew): `brew install jq`
- Debian/Ubuntu: `sudo apt update && sudo apt install -y jq`
- Fedora/RHEL с доступным пакетом: `sudo dnf install -y jq`
- Windows (PowerShell/winget): `winget install --id jqlang.jq -e` (при необходимости откройте новый терминал).

Если jq не установлен, удалите из curl-команды окончание `| jq .` — API вернёт исходный JSON. jq не требуется для самого Python-скрипта.

## Запуск

Только выгрузка пользователей, без изменений в Мессенджере:

```bash
python3 y360_users_messenger.py --export-only
```

Полный интерактивный сценарий:

```bash
python3 y360_users_messenger.py
```

Для Windows замените `python3` на `py -3` (или `python`).

После выгрузки CSV:
1. Выберите 1 — добавление пользователей (0 — завершение).
2. Введите chat_id.
3. Выберите 1 — members (чат) или 2 — subscribers (канал).
4. Проверьте название, тип объекта, количество новых пользователей.
5. Выберите тест на одном пользователе или массовое добавление.
6. Введите YES для подтверждения. Без подтверждения изменения не выполняются.

Скрипт исключает уже найденных участников, дубликаты и записи с признаками робота, увольнения или отключения; отправляет пакеты до 500 пользователей. При ошибке пакета дальнейшая отправка прекращается. При неопределённом результате POST проверьте состав чата перед повторным запуском. На время операции не меняйте роли участников параллельно.

## Результаты

В каталоге скрипта создаются:
- `users_<org>_<timestamp>.csv` — список пользователей организации.
- `messenger_result_<org>_<timestamp>.csv` — отчёт по выбранной операции: SUCCESS (API подтвердил), UNCONFIRMED (результат не подтверждён), NOT_SENT (не отправлено).

CSV в UTF-8 с BOM, разделитель — точка с запятой.

## Структура

- `export_users.py` — экспорт пользователей (исходный проект: [Y360_export_yandex360_users](https://github.com/MilekhinAV/Y360_export_yandex360_users)).
- `y360_users_messenger.py` — основной CLI.
- `setup_env.py` — безопасное создание локального .env.
- `.gitignore` — исключение токенов, выгрузок и служебных файлов.

## Документация

- [Яндекс 360 API](https://yandex.ru/dev/api360/doc/ru/)
- [Bot API: управление участниками](https://yandex.ru/dev/messenger/doc/ru/api-requests/chat-members)
- [Документация Bot API](https://yandex.ru/dev/messenger/doc/ru/)
