# Shifts Bot

Telegram-бот + Mini App для календаря рабочих смен и подсчёта заработка.

## Стек
- Python 3.11+
- aiogram 3
- Railway (хостинг)

## Быстрый старт

1. Скопируй `.env.example` → `.env` и вставь токен бота
2. Установи зависимости:
```bash
pip install -r requirements.txt
```
3. Запусти:
```bash
python -m bot.main
```

## Деплой на Railway

1. Создай проект на [railway.app](https://railway.app)
2. Подключи этот репозиторий
3. Добавь переменные окружения `BOT_TOKEN` и `WEBAPP_URL`
4. Deploy

## Mini App (GitHub Pages)

Settings → Pages → Source: **GitHub Actions**. После пуша в `main` папка `webapp/` публикуется на `https://<ник>.github.io/shifts-bot/` — этот адрес и есть `WEBAPP_URL`. Бот при старте сам ставит кнопку меню.

## Хранение данных (Postgres)

Данные пользователей лежат на сервере (таблица `user_data`, одна JSON-запись на Telegram id), а не в телефоне.
Бот поднимает рядом с собой API (`GET/PUT /api/data`), доступ по подписи Telegram `initData`.

На Railway:
1. В проекте: **New → Database → Add PostgreSQL**.
2. В сервисе бота → **Variables** → **New Variable** → `DATABASE_URL` = ссылка на `DATABASE_URL` из Postgres (Variable Reference).
3. В сервисе бота → **Settings → Networking → Generate Domain** (появится `RAILWAY_PUBLIC_DOMAIN`, бот сам передаст адрес API в Mini App).

Без `DATABASE_URL` бот использует локальный SQLite (`data.db`) — годится для разработки, на Railway такие данные пропадут при деплое.

## Shifts 2.0

- Новый экран с фактическим и запланированным заработком (по введённым пользователем данным), ближайшей сменой и целью.
- Планировщик 2/2, 4/2, 5/2, 3/3 добавляет только отсутствующие даты.
- Полный личный JSON и CSV по месяцу: «Ещё → Твои данные».
- Совместимость с исходным `shifts_v1_<user_id>` и API `/api/data`: таблицы и сервер не меняются.
- Перед заменой локальной копии сохраняется резервный снимок; серверные данные проверяются перед записью. Если нет общей версии или конфликтует одно поле, запись приостанавливается, обе версии доступны для экспорта. Это не серверная транзакционная блокировка: старый API не поддерживает CAS, поэтому не редактируйте одновременно с двух старых клиентов.
- Регрессия: `node --test tests/workspace.test.cjs`; браузер: `pip install playwright && python -m playwright install chromium && python tests/browser_test.py`.

Обновление публикуется через GitHub Pages; не требуется изменение базы данных, переменных окружения, перезапуск или перенос сервера. Перед любыми отдельными серверными изменениями сделайте проверенный дамп текущей базы.

## AutoBook: GEEK only

Section «Авто-доп. смена» in main and More. API uses Telegram initData; users request a binding to their own 8-digit worker ID and the admin verifies ownership outside the bot before running `/autobook_approve TELEGRAM_ID WORK_ID` in a private bot chat. The user can retrieve both identifiers using `/autobook_id`. One verified worker ID cannot be bound to two Telegram accounts. A binding cannot be changed by the user after approval.

Choose up to 20 dates, one day/night shift per date, and explicitly authorize automatic booking. The worker visits the public organizer form at most once per 10 minutes per pending request, with one headless browser and one sequential context per employee (multiple dates use the same loaded page). The browser is closed after each batch, and not launched at all when the queue is empty. This assumes the organizers permit ordinary automated bookings. No hidden API, CAPTCHA bypass, HAI booking, or external cancellation. Exact matching by date, GEEK and day/night; verified by «Ваша смена» + «Отменить» on the specific card. Confirmed bookings never retry. Definite visible rejection due to no availability returns to the queue. Ambiguous click outcomes trigger read-only verification; no repeat clicks without an explicit rejection. Telegram notifications describe confirmed, failed, blocked and expired requests. A durable lease and claim token prevent concurrent duplicate clicks. Error notifications are deduplicated.

Oracle install (existing Ubuntu shifts-bot service; DB `shifts_live`, port 8091):
```bash
cd ~/shifts-bot
git status --short  # must be clean; don't overwrite local changes
git pull --ff-only origin main
bash scripts/enable-autobook.sh YOUR_TELEGRAM_NUMERIC_ID
```
This script verifies a separate PostgreSQL backup, installs headless Chromium and smoke-tests it, adds optional environment variables without changing existing database settings, then restarts only shifts-bot. It restores the prior environment if the health/queue-file check fails. The new `~/shifts-autobook/autobook.sqlite3` must be included in future separate backups (use SQLite online backup, not a live file copy). It is independent of existing user_data and motivation subscriptions. Default disabled; the old bot and frontend continue working before server installation. No production system is changed by the test suite. Tests include live-browser fixtures, mocked booking confirmation/rejection, SQLite restart and isolation, and the original Mini App regression.
