import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import MenuButtonWebApp, WebAppInfo

from aiohttp import web

from bot.api import create_app
from bot.config import BOT_TOKEN, DATABASE_URL, DB_ENV_NAMES, PORT, SQLITE_PATH, webapp_url
from bot.storage import make_storage
from bot.handlers import start

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main() -> None:
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML)
    )
    dp = Dispatcher()

    # Подключаем роутеры
    dp.include_router(start.router)

    logger.info("Переменные окружения (имена), связанные с БД/Railway: %s", DB_ENV_NAMES or "нет")
    storage = make_storage(DATABASE_URL, SQLITE_PATH)
    await storage.init()

    runner = web.AppRunner(create_app(BOT_TOKEN, storage))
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
    try:
        await dp.start_polling(bot)
    finally:
        await runner.cleanup()
        await storage.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Бот остановлен")
