# Ultra-Fast File & Batch Delivery Engine (v2.3 Turbo)

import asyncio
import logging
import time
from typing import Any, Dict, List

from pyrogram import Client, enums
from pyrogram.errors import FloodWait
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import Config, DEFAULT_SETTINGS
from helper.database import db
from helper.utils import (
    ACTIVE_VERIFY_TOKENS,
    FSUB_PROMPT_MSGS,
    VERIFY_PROMPT_MSGS,
    VERIFY_SUCCESS_MSGS,
    build_caption,
    check_force_sub,
    clear_tracked_prompts,
    decode_b64,
    format_duration,
    is_admin,
    pop_fast_verify_link,
    reply_temp,
    runtime,
    schedule_auto_delete,
)
from script import Script

logger = logging.getLogger("FileStoreBot.Delivery")


async def deliver_payload(
    client: Client,
    msg: Message,
    payload: str,
    verified_once: bool = False,
) -> None:
    user = msg.from_user
    settings = db.get_settings()
    admin_user = is_admin(user.id)

    if not admin_user and settings.get("maintenance_mode", False):
        await reply_temp(
            client,
            msg,
            settings.get("maintenance_msg", DEFAULT_SETTINGS["maintenance_msg"]),
            delay=12,
        )
        return

    user_doc: Dict[str, Any] = {}
    if not admin_user:
        user_doc = await db.get_user(user.id)
        if bool(user_doc.get("is_banned", False)):
            await reply_temp(client, msg, "🚫 <b>You are banned from using this bot.</b>", delay=10)
            return

    if settings.get("fsub_auto_delete", True) and user.id in FSUB_PROMPT_MSGS:
        asyncio.create_task(clear_tracked_prompts(client, FSUB_PROMPT_MSGS, user.id))

    is_pro = admin_user or (float(user_doc.get("pro_until", 0)) > time.time())

    skip_fsub = is_pro and bool(settings.get("pro_bypass_fsub", False))
    if not skip_fsub:
        missing = await check_force_sub(client, user.id)
        if missing:
            buttons = []
            row = []
            for idx, (title, url, is_req) in enumerate(missing, start=1):
                icon = "🚪 Request" if is_req else "📢 Join"
                row.append(InlineKeyboardButton(f"{icon} {title[:18]}", url=url))
                if len(row) == 2 or idx == len(missing):
                    buttons.append(row)
                    row = []
            buttons.append(
                [
                    InlineKeyboardButton(
                        "🔄 Try Again",
                        url=f"https://t.me/{runtime.bot_username}?start={payload}",
                    )
                ]
            )
            kb = InlineKeyboardMarkup(buttons)
            fsub_pic = settings.get("force_sub_pic", "").strip()
            sent_fsub = None
            if fsub_pic:
                try:
                    sent_fsub = await msg.reply_photo(
                        photo=fsub_pic,
                        caption=settings["force_sub_text"],
                        reply_markup=kb,
                    )
                except Exception as exc:
                    logger.warning("Failed sending force_sub_pic: %s", exc)
            if not sent_fsub:
                sent_fsub = await msg.reply_text(
                    settings["force_sub_text"],
                    reply_markup=kb,
                    disable_web_page_preview=True,
                )

            if settings.get("fsub_auto_delete", True):
                FSUB_PROMPT_MSGS.setdefault(user.id, []).append(
                    (sent_fsub.chat.id, sent_fsub.id)
                )
            return

    short_mode = settings.get("shortener_mode", "direct")
    if settings.get("shortener_enabled") and not is_pro and not verified_once:
        needs_verify = False
        if short_mode == "per_link":
            needs_verify = True
        elif short_mode == "verify":
            if float(user_doc.get("verified_until", 0)) < time.time():
                needs_verify = True

        if needs_verify:
            if user.id in VERIFY_PROMPT_MSGS:
                asyncio.create_task(clear_tracked_prompts(client, VERIFY_PROMPT_MSGS, user.id))
            if user.id in VERIFY_SUCCESS_MSGS:
                asyncio.create_task(clear_tracked_prompts(client, VERIFY_SUCCESS_MSGS, user.id))

            token, verify_short = await pop_fast_verify_link()
            ACTIVE_VERIFY_TOKENS[token] = {
                "user_id": user.id,
                "payload": payload,
                "ts": time.time(),
            }
            asyncio.create_task(db.set_verify_token(user.id, token, payload))

            kb = [[InlineKeyboardButton("🔓 Verify & Unlock Files", url=verify_short)]]
            if settings.get("tutorial_url"):
                kb.append(
                    [InlineKeyboardButton("📺 How to Verify", url=settings["tutorial_url"])]
                )

            if short_mode == "per_link":
                ver_text = Script.VERIFY_PER_LINK_REQ_TXT
            else:
                expire_str = format_duration(int(settings.get("verify_expire", 43200)))
                ver_text = Script.VERIFY_REQ_TXT.format(expire=expire_str)

            sent_ver = await msg.reply_text(
                ver_text,
                reply_markup=InlineKeyboardMarkup(kb),
                disable_web_page_preview=True,
            )
            VERIFY_PROMPT_MSGS.setdefault(user.id, []).append(
                (sent_ver.chat.id, sent_ver.id)
            )
            return

    source_chat_id = Config.DB_CHANNEL_ID
    msg_ids: List[int] = []
    link_doc = await db.get_link(payload)

    if link_doc:
        ltype = link_doc.get("link_type", "")
        raw_ids = link_doc.get("msg_ids", [])
        if ltype == "batch_channel_range" and len(raw_ids) == 3:
            source_chat_id = int(raw_ids[0])
            s_id, e_id = int(raw_ids[1]), int(raw_ids[2])
            if s_id > e_id:
                s_id, e_id = e_id, s_id
            msg_ids = list(range(s_id, e_id + 1))
        elif ltype == "batch_range" and len(raw_ids) == 2:
            s_id, e_id = int(raw_ids[0]), int(raw_ids[1])
            if s_id > e_id:
                s_id, e_id = e_id, s_id
            msg_ids = list(range(s_id, e_id + 1))
        else:
            msg_ids = [int(i) for i in raw_ids]
        asyncio.create_task(db.increment_download(payload))
    elif payload.startswith("get_"):
        try:
            msg_ids = [int(decode_b64(payload[4:]))]
        except Exception:
            await reply_temp(client, msg, "❌ <b>Invalid or expired link!</b>", delay=8)
            return
    else:
        await reply_temp(client, msg, "❌ <b>File not found or link expired!</b>", delay=8)
        return

    if not msg_ids:
        await reply_temp(client, msg, "❌ <b>No files found in this link!</b>", delay=8)
        return

    status_msg = None
    if len(msg_ids) > 3:
        status_msg = await msg.reply_text(f"⚡ <b>Fetching {len(msg_ids)} files...</b>")

    protect = bool(settings.get("protect_content", False))
    use_custom_cap = bool(settings.get("use_custom_caption", False))
    sent_ids: List[int] = []

    fetched_msgs: List[Message] = []
    for i in range(0, len(msg_ids), 200):
        chunk = msg_ids[i : i + 200]
        try:
            res = await client.get_messages(source_chat_id, chunk)
            if isinstance(res, Message):
                res = [res]
            for m in res:
                if m and not m.empty:
                    fetched_msgs.append(m)
        except Exception as exc:
            logger.error("Error fetching from %s: %s", source_chat_id, exc)

    if not fetched_msgs:
        if status_msg:
            await status_msg.delete()
        await reply_temp(
            client, msg, "❌ <b>Files were deleted or channel unavailable!</b>", delay=8
        )
        return

    for idx, src_msg in enumerate(fetched_msgs, start=1):
        caption = build_caption(src_msg, settings) if use_custom_cap else None
        while True:
            try:
                kwargs: Dict[str, Any] = {
                    "chat_id": msg.chat.id,
                    "protect_content": protect,
                }
                if use_custom_cap and caption is not None and not src_msg.text:
                    kwargs["caption"] = caption
                    kwargs["parse_mode"] = enums.ParseMode.HTML
                sent = await src_msg.copy(**kwargs)
                sent_ids.append(sent.id)
                break
            except FloodWait as fw:
                await asyncio.sleep(fw.value + 1)
            except Exception as exc:
                logger.warning("Failed sending msg %s: %s", src_msg.id, exc)
                break
        if idx % 18 == 0:
            await asyncio.sleep(0.8)

    if status_msg:
        try:
            await status_msg.delete()
        except Exception:
            pass

    if not sent_ids:
        await reply_temp(client, msg, "❌ <b>Could not deliver files.</b>", delay=8)
        return

    if settings.get("auto_delete"):
        delay = max(10, int(settings.get("auto_delete_time", 600)))
        warn_tpl = settings.get("auto_delete_msg", DEFAULT_SETTINGS["auto_delete_msg"])
        after_txt = settings.get("after_delete_msg", DEFAULT_SETTINGS["after_delete_msg"])
        show_after = bool(settings.get("after_delete_enabled", False))
        try:
            warn_text = warn_tpl.format(time=format_duration(delay))
        except Exception:
            warn_text = warn_tpl

        notice = await msg.reply_text(warn_text, disable_web_page_preview=True)
        asyncio.create_task(
            schedule_auto_delete(
                client=client,
                chat_id=msg.chat.id,
                sent_msg_ids=sent_ids,
                notice_msg_id=notice.id,
                delay=delay,
                after_msg=after_txt,
                retry_payload=payload,
                show_after_msg=show_after,
            )
        )
