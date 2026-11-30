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
    await message.answer(
        "✨ Хочешь получать одну мотивационную подборку раз в неделю?\n"
        "Подключить: /motivation_on\n"
        "Отключить: /motivation_off"
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        "📖 <b>Доступные команды:</b>\n\n"
        "/start — главное меню\n"
        "/help — помощь\n"
        "/motivation_on — включить еженедельную мотивацию\n"
        "/motivation_off — отключить уведомления"
    )



@router.message(Command("motivation_on"))
async def motivation_on(message: Message, storage) -> None:
    await storage.set_motivation_subscription(message.chat.id, True)
    await message.answer(
        "🌙 Готово! Раз в неделю, по понедельникам в 09:00 по времени Польши, "
        "будет приходить мотивационное сообщение. Отключить можно командой /motivation_off."
    )


@router.message(Command("motivation_off"))
async def motivation_off(message: Message, storage) -> None:
    await storage.set_motivation_subscription(message.chat.id, False)
    await message.answer("🔕 Еженедельная мотивация отключена. Вернуть её можно командой /motivation_on.")


@router.callback_query(F.data == "open_app")
async def open_app(callback: CallbackQuery) -> None:
    await callback.answer("Сначала укажи WEBAPP_URL в настройках бота", show_alert=True)


@router.callback_query(F.data == "earnings")
async def earnings_cb(callback: CallbackQuery) -> None:
    await callback.answer("Открой Mini App для просмотра заработка", show_alert=True)


@router.callback_query(F.data == "settings")
async def settings_cb(callback: CallbackQuery) -> None:
    await callback.answer("Настройки внутри Mini App", show_alert=True)
