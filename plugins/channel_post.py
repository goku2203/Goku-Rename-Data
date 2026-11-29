# DB Channel Auto-Button Attachment (when auto_channel_button is ON in /settings)

from urllib.parse import quote

from pyrogram import Client, filters
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import Config
from helper.database import db
from helper.utils import encode_b64, generate_bot_link


@Client.on_message(filters.chat(Config.DB_CHANNEL_ID) & filters.channel)
async def on_db_channel_post(client: Client, msg: Message) -> None:
    if not db.get_settings().get("auto_channel_button", False):
        return
    if msg.reply_markup:
        return

    payload = f"get_{encode_b64(str(msg.id))}"
    await db.save_link(payload, "single", [msg.id], Config.OWNER_ID)
    primary, _, _ = await generate_bot_link(payload)

    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("📥 Get File", url=primary),
                InlineKeyboardButton(
                    "📤 Share", url=f"https://t.me/share/url?url={quote(primary)}"
                ),
            ]
        ]
    )
    try:
        await msg.edit_reply_markup(kb)
    except Exception:
        pass
