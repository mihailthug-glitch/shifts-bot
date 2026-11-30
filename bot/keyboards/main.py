from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
from bot.config import webapp_url


def main_keyboard() -> InlineKeyboardMarkup:
    buttons = []
    url = webapp_url()

    if url:
        buttons.append([
            InlineKeyboardButton(
                text="📅 Открыть приложение",
                web_app=WebAppInfo(url=url)
            )
        ])
    else:
        buttons.append([
            InlineKeyboardButton(
                text="📅 Открыть приложение (скоро)",
                callback_data="open_app"
            )
        ])

    buttons.append([
        InlineKeyboardButton(text="💰 Мой заработок", callback_data="earnings"),
        InlineKeyboardButton(text="⚙️ Настройки", callback_data="settings")
    ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)
