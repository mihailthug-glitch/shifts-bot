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
