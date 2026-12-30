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
