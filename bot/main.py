import asyncio
import logging
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import MenuButtonWebApp, WebAppInfo

from aiohttp import web

from bot.api import create_app
from bot.config import BOT_TOKEN, DATABASE_URL, DB_ENV_NAMES, PORT, SQLITE_PATH, webapp_url
from bot.storage import make_storage
from bot.handlers import start, autobook as autobook_handlers

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


MOTIVATION_MESSAGES = [
    "🌱 Новая неделя — новый шанс стать ближе к своей цели. Не обязательно делать всё идеально: достаточно двигаться вперёд шаг за шагом.",
    "💪 Твоя работа — это часть большого плана. Береги силы, отмечай прогресс и помни, ради чего стараешься.",
    "🎯 Маленькие суммы и маленькие шаги складываются в большие результаты. На этой неделе выбери одну финансовую цель и двигайся к ней.",
    "🔥 Не сравнивай свой темп с чужим. Стабильность, грамотный отдых и последовательность сильнее одного рывка на износ.",
    "✨ Проверь свой календарь смен, запланируй отдых и оставь место для жизни вне работы. Баланс тоже приближает к цели.",
    "🚀 Каждая неделя — возможность стать чуть увереннее в завтрашнем дне. Отметь даже небольшой личный прогресс."
]


async def motivation_scheduler(bot: Bot, storage) -> None:
    timezone = ZoneInfo("Europe/Warsaw")
    message_index = 0
    while True:
        now = datetime.now(timezone)
        days_until_monday = (0 - now.weekday()) % 7
        next_run = now.replace(hour=9, minute=0, second=0, microsecond=0) + timedelta(days=days_until_monday)
        if next_run <= now:
            next_run += timedelta(days=7)
        await asyncio.sleep(max(1, (next_run - now).total_seconds()))

        try:
            chat_ids = await storage.get_motivation_subscribers()
        except Exception:
            logger.exception("Не удалось получить подписчиков мотивации")
            continue

        message = "🌟 <b>Твоя мотивация на неделю</b>\n\n" + MOTIVATION_MESSAGES[message_index % len(MOTIVATION_MESSAGES)]
        message_index += 1
        for chat_id in chat_ids:
            try:
                await bot.send_message(chat_id, message)
            except Exception:
                logger.exception("Не удалось отправить мотивацию в чат %s", chat_id)


async def main() -> None:
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML)
    )
    dp = Dispatcher()

    # Подключаем роутеры
    dp.include_router(start.router)
    dp.include_router(autobook_handlers.router)

    logger.info("Переменные окружения (имена), связанные с БД/Railway: %s", DB_ENV_NAMES or "нет")
    storage = make_storage(DATABASE_URL, SQLITE_PATH)
    await storage.init()
    dp["storage"] = storage

    autobook = None
    if os.getenv("AUTOBOOK_ENABLED") == "1":
        try:
            from bot.autobook_store import AutoBookStore
            from bot.autobook_worker import scheduler as autobook_scheduler
            if not autobook_handlers.admins():
                raise ValueError("AUTOBOOK_ADMIN_IDS missing")
            autobook = AutoBookStore(os.environ["AUTOBOOK_DB_PATH"])
            if os.path.realpath(autobook.path) == os.path.realpath(SQLITE_PATH):
                raise ValueError("AutoBook must use separate storage")
            await autobook.init()
        except Exception as exc:
            logger.error("AutoBook disabled; setup incomplete (%s)", type(exc).__name__)
            autobook = None
    dp["autobook"] = autobook
    runner = web.AppRunner(create_app(BOT_TOKEN, storage, autobook))
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    logger.info("API слушает порт %s", PORT)

    url = webapp_url()
    if url:
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(text="Смены", web_app=WebAppInfo(url=url))
        )
        logger.info("Menu button -> %s", url)

    logger.info("Бот запускается...")
    scheduler_task = asyncio.create_task(motivation_scheduler(bot, storage))
    autobook_task = asyncio.create_task(autobook_scheduler(bot, autobook)) if autobook else None
    try:
        await dp.start_polling(bot)
    finally:
        if autobook_task:
            autobook_task.cancel()
            await asyncio.gather(autobook_task, return_exceptions=True)
        scheduler_task.cancel()
        try:
            await scheduler_task
        except asyncio.CancelledError:
            pass
        await runner.cleanup()
        await storage.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Бот остановлен")
