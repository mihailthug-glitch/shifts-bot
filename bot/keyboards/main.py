from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
from bot.config import WEBAPP_URL


def main_keyboard() -> InlineKeyboardMarkup:
    buttons = []

    if WEBAPP_URL:
        buttons.append([
            InlineKeyboardButton(
                text="📅 Открыть календарь смен",
                web_app=WebAppInfo(url=WEBAPP_URL)
            )
        ])
    else:
        buttons.append([
            InlineKeyboardButton(
                text="📅 Открыть календарь смен (скоро)",
                callback_data="open_app"
            )
        ])

    buttons.append([
        InlineKeyboardButton(text="💰 Мой заработок", callback_data="earnings"),
        InlineKeyboardButton(text="⚙️ Настройки", callback_data="settings")
    ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)
