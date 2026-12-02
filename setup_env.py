from pathlib import Path
from getpass import getpass
import os

path = Path(__file__).resolve().parent / ".env"

if path.exists():
    raise SystemExit(".env уже существует. Перезапись отменена.")

org = input("ORG_ID: ").strip()
oauth = getpass("OAUTH_TOKEN: ").strip()
bot = getpass("BOT_TOKEN: ").strip()

if not org.isdigit() or not oauth or not bot:
    raise SystemExit("Некорректные параметры.")

with os.fdopen(
    os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600),
    "w",
    encoding="utf-8"
) as f:
    f.write(f"ORG_ID={org}\n")
    f.write(f"OAUTH_TOKEN={oauth}\n")
    f.write(f"BOT_TOKEN={bot}\n")

print(f".env успешно создан: {path}")
