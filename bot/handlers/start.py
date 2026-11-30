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
        "Скоро здесь появится Mini App с календарём и статистикой.",
        reply_markup=main_keyboard()
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        "📖 <b>Доступные команды:</b>\n\n"
        "/start — главное меню\n"
        "/help — помощь\n\n"
        "Mini App пока в разработке."
    )


@router.callback_query(F.data == "open_app")
async def open_app(callback: CallbackQuery) -> None:
    await callback.answer("Mini App скоро будет готов 🔥", show_alert=True)
