from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.filters import CommandStart, Command

from bot.keyboards.main import main_keyboard

router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await message.answer(
        "👋 Привет!\n\n"
        "Я бот для учёта рабочих смен и подсчёта заработка.\n\n"
        "Нажми кнопку ниже, чтобы открыть приложение.",
        reply_markup=main_keyboard()
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        "📖 <b>Доступные команды:</b>\n\n"
        "/start — главное меню\n"
        "/help — помощь"
    )


@router.callback_query(F.data == "open_app")
async def open_app(callback: CallbackQuery) -> None:
    await callback.answer("Сначала укажи WEBAPP_URL в настройках бота", show_alert=True)


@router.callback_query(F.data == "earnings")
async def earnings_cb(callback: CallbackQuery) -> None:
    await callback.answer("Открой Mini App для просмотра заработка", show_alert=True)


@router.callback_query(F.data == "settings")
async def settings_cb(callback: CallbackQuery) -> None:
    await callback.answer("Настройки внутри Mini App", show_alert=True)
