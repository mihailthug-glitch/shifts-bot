#!/usr/bin/env bash
# Run as the existing ubuntu service user from ~/shifts-bot after updating main.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
ADMIN="${1:-}"
[[ "$ADMIN" =~ ^[0-9]+$ ]] || { echo "Usage: $0 YOUR_TELEGRAM_NUMERIC_ID"; exit 1; }
test -f .env && test -x .venv/bin/python
# Verify known live service and database before changing only the optional feature.
sudo systemctl is-active --quiet shifts-bot
DB=$(.venv/bin/python - <<'PY'
from dotenv import dotenv_values
from urllib.parse import urlparse
print(urlparse(dotenv_values(".env").get("DATABASE_URL","")).path.lstrip("/"))
PY
)
[[ "$DB" == shifts_live ]] || { echo "Unexpected DB name; stopped without modifying .env"; exit 1; }
mkdir -p "$HOME/shifts-rescue" "$HOME/shifts-autobook"
chmod 700 "$HOME/shifts-rescue" "$HOME/shifts-autobook"
STAMP=$(date +%Y%m%d-%H%M%S)
DUMP="$HOME/shifts-rescue/pre-autobook-$STAMP.dump"
sudo -u postgres pg_dump -Fc -d "$DB" > "$DUMP.part"
test -s "$DUMP.part"
pg_restore -l "$DUMP.part" >/dev/null
mv "$DUMP.part" "$DUMP"
echo "Verified backup: $DUMP"
sudo -u postgres psql -d "$DB" -Atc 'SELECT count(*) FROM user_data'
# Chromium is optional, use only its headless shell and install OS deps.
.venv/bin/python -m pip install -r requirements-autobook.txt
.venv/bin/python -m playwright install --with-deps --only-shell chromium
.venv/bin/python - <<'PY'
import asyncio
from playwright.async_api import async_playwright
async def check():
    async with async_playwright() as p:
        browser=await p.chromium.launch(headless=True)
        page=await browser.new_page()
        await page.set_content("<h1>AutoBook ready</h1>")
        assert await page.locator("h1").inner_text()=="AutoBook ready"
        await browser.close()
asyncio.run(check())
PY
BACKUP="$HOME/shifts-rescue/env-pre-autobook-$STAMP"
cp .env "$BACKUP"
export ADMIN
.venv/bin/python - <<'PY'
import os
from pathlib import Path
path=Path(".env")
lines=path.read_text().splitlines()
keys={"AUTOBOOK_ENABLED","AUTOBOOK_DB_PATH","AUTOBOOK_ADMIN_IDS","AUTOBOOK_CHROMIUM_PATH"}
lines=[s for s in lines if s.split("=",1)[0].strip() not in keys]
lines.extend(["AUTOBOOK_ENABLED=1","AUTOBOOK_DB_PATH="+str(Path.home()/"shifts-autobook/autobook.sqlite3"),"AUTOBOOK_ADMIN_IDS="+os.environ["ADMIN"]])
tmp=path.with_name(".env.autobook.tmp")
tmp.write_text("\n".join(lines)+"\n")
tmp.chmod(0o600);tmp.replace(path)
PY
if ! sudo systemctl restart shifts-bot; then
  cp "$BACKUP" .env
  sudo systemctl restart shifts-bot
  exit 1
fi
# Check existing API and new endpoint; neither call accesses employee data.
if ! curl -fsS --retry 8 --retry-connrefused --retry-delay 2 http://127.0.0.1:8091/health || ! test -s "$HOME/shifts-autobook/autobook.sqlite3"; then
  cp "$BACKUP" .env
  sudo systemctl restart shifts-bot
  echo "AutoBook setup failed; previous environment restored."
  exit 1
fi
echo
sudo -u postgres psql -d "$DB" -Atc 'SELECT count(*) FROM user_data'
systemctl is-active shifts-bot
echo "AutoBook enabled; open Telegram Mini App. Approve verified employees using /autobook_approve TG_ID WORK_ID"
