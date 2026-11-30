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
3. Добавь переменную окружения `BOT_TOKEN`
4. Deploy
