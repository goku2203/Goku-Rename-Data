# Central Interactive State Router + Instant Automatic Link Generator + /genlink

import asyncio
import html
import logging
import re

from pyrogram import Client, filters
from pyrogram.types import Message

from config import Config
from helper.database import db
from helper.utils import (
    USER_STATES,
    can_upload,
    create_single_link,
    encode_b64,
    generate_bot_link,
    get_user_lock,
    is_admin,
    refill_verify_pool,
    reply_temp,
    send_link_card,
    user_replies_allowed,
)
from plugins.batch import handle_batch_state
from plugins.settings import handle_setting_input
from plugins.template import handle_template_state

logger = logging.getLogger("FileStoreBot.AutoLink")

COMMANDS = [
    "start",
    "help",
    "settings",
    "batch",
    "genlink",
    "post",
    "template",
    "broadcast",
    "pbroadcast",
    "stats",
    "ping",
    "cancel",
    "myplan",
    "addpro",
    "delpro",
    "prolist",
    "ban",
    "unban",
    "banlist",
]


@Client.on_message(filters.command("genlink") & filters.private)
async def cmd_genlink(client: Client, msg: Message) -> None:
    if not can_upload(msg.from_user.id):
        return
    target = msg.reply_to_message
    if not target:
        await reply_temp(
            client,
            msg,
            "🔗 Reply to any file/message with <code>/genlink</code> — or send any file directly!",
            delay=8,
        )
        return

    if (
        target.forward_from_chat
        and target.forward_from_chat.id == Config.DB_CHANNEL_ID
        and target.forward_from_message_id
    ):
        db_id = target.forward_from_message_id
        payload = f"get_{encode_b64(str(db_id))}"
        await db.save_link(payload, "single", [db_id], msg.from_user.id)
        primary, raw, shortened = await generate_bot_link(payload)
    else:
        _, primary, raw, shortened = await create_single_link(client, target, msg.from_user.id)

    await send_link_card(msg, primary, raw, shortened, label="Single File")
    asyncio.create_task(refill_verify_pool())


@Client.on_message(filters.private & ~filters.command(COMMANDS))
async def private_router(client: Client, msg: Message) -> None:
    user = msg.from_user
    if not user:
        return

    lock = get_user_lock(user.id)
    async with lock:
        state = USER_STATES.get(user.id)
        if state:
            mode = state["mode"]
            if mode == "edit_setting":
                await handle_setting_input(client, msg, state["data"])
                return
            if mode.startswith("batch_"):
                await handle_batch_state(client, msg, state)
                return
            if mode.startswith("tpl_"):
                await handle_template_state(client, msg, state)
                return

    if not can_upload(user.id):
        if user_replies_allowed(user.id):
            await reply_temp(
                client, msg, "👋 Click any valid file link to receive your files!", delay=6
            )
        return

    has_media = bool(
        msg.document
        or msg.video
        or msg.audio
        or msg.photo
        or msg.animation
        or msg.voice
        or msg.video_note
    )
    txt_body = (msg.text or msg.caption or "").strip()
    has_link = bool(re.search(r"https?://|t\.me/", txt_body, re.IGNORECASE))

    if not has_media and not has_link and not is_admin(user.id):
        return

    status = await msg.reply_text("⚡ <b>Generating instant link...</b>", quote=True)
    try:
        db_short_id = str(Config.DB_CHANNEL_ID).replace("-100", "", 1)
        db_id = None
        priv_match = re.search(r"t\.me/c/(\d+)/(\d+)", txt_body)

        if (
            msg.forward_from_chat
            and msg.forward_from_chat.id == Config.DB_CHANNEL_ID
            and msg.forward_from_message_id
        ):
            db_id = msg.forward_from_message_id
        elif f"t.me/c/{db_short_id}/" in txt_body:
            tail = (
                txt_body.split(f"t.me/c/{db_short_id}/", 1)[1]
                .split()[0]
                .split("?")[0]
                .rstrip("/")
            )
            if tail.isdigit():
                db_id = int(tail)
        elif priv_match and not has_media:
            src_cid = int(f"-100{priv_match.group(1)}")
            src_mid = int(priv_match.group(2))
            fetched = await client.get_messages(src_cid, src_mid)
            if fetched and not fetched.empty:
                _, primary, raw, shortened = await create_single_link(client, fetched, user.id)
                await status.delete()
                await send_link_card(msg, primary, raw, shortened, label="Private Channel Auto")
                asyncio.create_task(refill_verify_pool())
                return

        if db_id:
            payload = f"get_{encode_b64(str(db_id))}"
            await db.save_link(payload, "single", [db_id], user.id)
            primary, raw, shortened = await generate_bot_link(payload)
        else:
            _, primary, raw, shortened = await create_single_link(client, msg, user.id)

        await status.delete()
        await send_link_card(msg, primary, raw, shortened, label="Auto Instant")
        asyncio.create_task(refill_verify_pool())
    except Exception as exc:
        logger.error("Auto-link error: %s", exc)
        await status.edit_text(
            f"❌ <b>Failed to store!</b> Ensure I am Admin in DB Channel.\n"
            f"<code>{html.escape(str(exc))}</code>"
        )
