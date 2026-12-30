import os
from aiogram import Router
from aiogram.filters import Command
from aiogram.enums import ChatType
from aiogram.types import Message

router=Router()

def admins():
    return {int(v.strip()) for v in os.getenv("AUTOBOOK_ADMIN_IDS","").split(",") if v.strip().isdigit()}

@router.message(Command("autobook_approve"))
async def approve(message: Message, autobook=None):
    if message.chat.type!=ChatType.PRIVATE or not message.from_user or message.from_user.id not in admins():
        return
    if autobook is None:
        await message.answer("AutoBook не включён.")
        return
    parts=(message.text or "").split()
    if len(parts)!=3 or not parts[1].isdigit():
        await message.answer("Команда после проверки личности сотрудника: /autobook_approve TELEGRAM_ID WORK_ID")
        return
    try:
        uid=int(parts[1])
        await autobook.approve(uid,parts[2])
    except ValueError as exc:
        await message.answer(str(exc))
        return
    await message.answer("✅ Рабочий ID подтверждён. Пользователь может запускать автозапись.")
    try:
        await message.bot.send_message(uid,"✅ Твой рабочий ID подтверждён. Теперь в Mini App можно запускать авто-доп. смены.")
    except Exception:
        pass

@router.message(Command("autobook_id"))
async def own_id(message: Message, autobook=None):
    if message.chat.type!=ChatType.PRIVATE or not message.from_user:
        return
    uid=message.from_user.id
    binding=await autobook.get_binding(uid) if autobook else None
    if not binding:
        await message.answer(f"Telegram ID: <code>{uid}</code>\nРабочий ID ещё не указан в Mini App.")
    else:
        await message.answer(f"Telegram ID: <code>{uid}</code>\nРабочий ID: <code>{binding['employee_id']}</code>\n"+("Подтверждён" if binding["approved"] else "Ожидает проверки администратора"))
