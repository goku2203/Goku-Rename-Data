import datetime
import logging

from pyrogram import Client, StopPropagation, enums, filters
from pyrogram.errors import UserNotParticipant
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from config import Config
from helper.database import goku_stark
from script import script


async def access_error(client, update):
    user = await goku_stark.add_user(client, update)
    status = user.get("ban_status") or {}
    if status.get("is_banned"):
        elapsed = datetime.date.today() - datetime.date.fromisoformat(
            status["banned_on"]
        )
        if elapsed.days < status["ban_duration"]:
            return "You are banned. Please contact the bot admin."
        await goku_stark.remove_ban(update.from_user.id)
    if Config.FORCE_SUB and update.from_user.id not in Config.ADMIN:
        try:
            member = await client.get_chat_member(Config.FORCE_SUB, update.from_user.id)
        except UserNotParticipant:
            return script.FORCE_SUB_TEXT
        if member.status not in (
            enums.ChatMemberStatus.MEMBER,
            enums.ChatMemberStatus.ADMINISTRATOR,
            enums.ChatMemberStatus.OWNER,
        ):
            return script.FORCE_SUB_TEXT


async def check_access(client, update, callback=False):
    try:
        error = await access_error(client, update)
    except Exception:
        logging.exception("Access check failed")
        error = "Could not verify access. Please try again later."
    if not error:
        return
    try:
        if callback:
            await update.answer(error.strip("*"), show_alert=True)
        else:
            markup = None
            if error == script.FORCE_SUB_TEXT:
                channel = Config.FORCE_SUB
                url = (
                    f"https://t.me/{channel}"
                    if isinstance(channel, str)
                    else (await client.get_chat(channel)).invite_link
                )
                if url:
                    markup = InlineKeyboardMarkup(
                        [[InlineKeyboardButton("Join Update Channel", url=url)]]
                    )
            await update.reply_text(error, reply_markup=markup)
    finally:
        raise StopPropagation


@Client.on_message(filters.private & filters.incoming, group=-10)
async def guard_message(client, message):
    await check_access(client, message)


@Client.on_callback_query(group=-10)
async def guard_callback(client, query):
    if query.data not in ("cancel_task", "cancel_queue", "close"):
        await check_access(client, query, callback=True)
