# User & Admin Start Page, Smooth Inline Navigation & Turbo 0ms Verify Callback

import asyncio
import html
import logging
import time
from typing import Optional, Tuple

from pyrogram import Client, filters
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    User,
)

from config import DEFAULT_SETTINGS
from helper.database import db
from helper.utils import (
    ACTIVE_VERIFY_TOKENS,
    KNOWN_USERS_SET,
    USER_STATES,
    VERIFY_PROMPT_MSGS,
    VERIFY_SUCCESS_MSGS,
    clear_tracked_prompts,
    delete_message_ids,
    format_duration,
    is_admin,
    reply_temp,
    runtime,
    safe_delete_msg,
    safe_edit,
    schedule_delete_msgs,
    send_log,
    user_replies_allowed,
)
from plugins.delivery import deliver_payload
from plugins.pro_users import build_plan_text
from script import Script

logger = logging.getLogger("FileStoreBot.Start")


def build_start_view(user: User) -> Tuple[str, Optional[InlineKeyboardMarkup]]:
    settings = db.get_settings()
    first = html.escape(user.first_name or "User")
    last = html.escape(user.last_name or "")
    mention = f"<a href='tg://user?id={user.id}'>{first}</a>"
    username = f"@{user.username}" if user.username else "None"

    try:
        welcome = settings["start_text"].format(
            first=first, last=last, mention=mention, id=user.id, username=username
        )
    except Exception:
        welcome = settings["start_text"]

    if is_admin(user.id):
        buttons = [
            [
                InlineKeyboardButton("⚙️ Bot Settings", callback_data="set:home"),
                InlineKeyboardButton("🎬 Post Builder", callback_data="tpl:start_new"),
            ],
            [
                InlineKeyboardButton("📦 Create Batch", callback_data="bat:menu"),
                InlineKeyboardButton("📊 Live Stats", callback_data="util:stats"),
            ],
        ]
    else:
        enabled_btns = []
        if settings.get("show_btn_myplan", True):
            enabled_btns.append(InlineKeyboardButton(Script.BTN_MY_PLAN, callback_data="start:myplan"))
        if settings.get("show_btn_about", True):
            enabled_btns.append(InlineKeyboardButton(Script.BTN_ABOUT, callback_data="start:about"))
        if settings.get("show_btn_help", True):
            enabled_btns.append(InlineKeyboardButton(Script.BTN_HELP, callback_data="start:help"))
        if settings.get("show_btn_admin", True):
            enabled_btns.append(InlineKeyboardButton(Script.BTN_ADMIN, callback_data="start:admin"))
        buttons = [enabled_btns[i : i + 2] for i in range(0, len(enabled_btns), 2)]

    return welcome, InlineKeyboardMarkup(buttons) if buttons else None


@Client.on_message(filters.command("start") & filters.private)
async def cmd_start(client: Client, msg: Message) -> None:
    user = msg.from_user
    USER_STATES.pop(user.id, None)

    if user.id not in KNOWN_USERS_SET:
        KNOWN_USERS_SET.add(user.id)
        is_new = await db.add_user(user.id)
        if is_new:
            first = html.escape(user.first_name or "User")
            mention = f"<a href='tg://user?id={user.id}'>{first}</a>"
            uname = f"@{user.username}" if user.username else "None"
            asyncio.create_task(
                send_log(
                    client,
                    Script.NEW_USER_LOG_TXT.format(
                        mention=mention, user_id=user.id, username=uname
                    ),
                )
            )

    args = (msg.text or "").split(maxsplit=1)
    if len(args) > 1 and args[1].strip():
        payload = args[1].strip()

        if payload.startswith("verify_"):
            token = payload[7:]
            settings = db.get_settings()

            if user.id in VERIFY_PROMPT_MSGS:
                asyncio.create_task(clear_tracked_prompts(client, VERIFY_PROMPT_MSGS, user.id))
            if user.id in VERIFY_SUCCESS_MSGS:
                asyncio.create_task(clear_tracked_prompts(client, VERIFY_SUCCESS_MSGS, user.id))

            pending = ""
            valid = False
            ram_entry = ACTIVE_VERIFY_TOKENS.get(token)
            if ram_entry and ram_entry.get("user_id") == user.id:
                ACTIVE_VERIFY_TOKENS.pop(token, None)
                pending = ram_entry.get("payload", "")
                valid = True
            else:
                user_doc = await db.get_user(user.id)
                if user_doc.get("verify_token") and user_doc.get("verify_token") == token:
                    pending = user_doc.get("pending_payload", "")
                    valid = True

            if valid:
                short_mode = settings.get("shortener_mode", "direct")
                if short_mode == "per_link":
                    asyncio.create_task(db.consume_verify_token(user.id))
                    ok_text = Script.VERIFY_PER_LINK_SUCCESS_TXT
                else:
                    expire = int(settings.get("verify_expire", 43200))
                    asyncio.create_task(db.mark_verified(user.id, expire))
                    ok_text = Script.VERIFY_SUCCESS_TXT.format(expire=format_duration(expire))

                ok_msg = await msg.reply_text(ok_text)
                VERIFY_SUCCESS_MSGS.setdefault(user.id, []).append((ok_msg.chat.id, ok_msg.id))

                if settings.get("verify_success_auto_delete", True):
                    ver_del_sec = max(3, int(settings.get("verify_success_delete_time", 15)))
                    schedule_delete_msgs(client, ok_msg.chat.id, [ok_msg.id], ver_del_sec)

                if pending:
                    await deliver_payload(client, msg, pending, verified_once=True)
                return

            await reply_temp(
                client, msg, "⚠️ <b>Invalid or expired verification link!</b>", delay=10
            )
            return

        await deliver_payload(client, msg, payload)
        return

    settings = db.get_settings()
    if not is_admin(user.id) and settings.get("maintenance_mode", False):
        await msg.reply_text(
            settings.get("maintenance_msg", DEFAULT_SETTINGS["maintenance_msg"]),
            disable_web_page_preview=True,
        )
        return

    welcome, kb = build_start_view(user)
    start_pic = settings.get("start_pic", "").strip()
    if start_pic:
        try:
            await msg.reply_photo(photo=start_pic, caption=welcome, reply_markup=kb)
            return
        except Exception as exc:
            logger.warning("Failed sending start_pic: %s", exc)

    await msg.reply_text(welcome, reply_markup=kb, disable_web_page_preview=True)


@Client.on_callback_query(filters.regex(r"^start:"))
async def start_nav_callbacks(client: Client, cb: CallbackQuery) -> None:
    action = cb.data.split(":", 1)[1]
    user = cb.from_user
    settings = db.get_settings()
    back_kb = InlineKeyboardMarkup(
        [[InlineKeyboardButton(Script.BTN_BACK, callback_data="start:home")]]
    )

    if action == "home":
        welcome, kb = build_start_view(user)
        await safe_edit(cb, welcome, kb)
        await cb.answer()
        return

    if action == "myplan":
        txt = await build_plan_text(user.id)
        await safe_edit(cb, txt, back_kb)
        await cb.answer()
        return

    if action == "about":
        raw = settings.get("about_text", Script.ABOUT_TXT)
        try:
            txt = raw.format(bot_username=runtime.bot_username)
        except Exception:
            txt = raw
        await safe_edit(cb, txt, back_kb)
        await cb.answer()
        return

    if action == "help":
        txt = settings.get("help_text", Script.HELP_TXT)
        await safe_edit(cb, txt, back_kb)
        await cb.answer()
        return

    if action == "admin":
        txt = settings.get("admin_text", Script.ADMIN_TXT)
        await safe_edit(cb, txt, back_kb)
        await cb.answer()
        return


@Client.on_message(filters.command("help") & filters.private)
async def cmd_help(client: Client, msg: Message) -> None:
    if not user_replies_allowed(msg.from_user.id):
        return
    base = db.get_settings().get("help_text", Script.HELP_TXT)
    if is_admin(msg.from_user.id):
        base += (
            "\n\n🛠️ <b>Admin Commands:</b>\n"
            "• <b>Send File/Link</b> — Instant 1-Tap Copy Link\n"
            "• <code>/settings</code> — Live Master Control Panel\n"
            "• <code>/batch</code> — Fast Range (DB/Private) &amp; Multi-File Batch\n"
            "• <code>/post</code> — Quality Template Builder (480p/720p/1080p)\n"
            "• <code>/genlink</code> — Reply to file for instant link\n"
            "• <code>/addpro</code> / <code>/delpro</code> / <code>/prolist</code> — VIP Pro\n"
            "• <code>/ban</code> / <code>/unban</code> / <code>/banlist</code> — Moderation\n"
            "• <code>/broadcast</code> / <code>/pbroadcast</code> — Broadcast (+Pin)\n"
            "• <code>/stats</code> | <code>/ping</code> | <code>/cancel</code>"
        )
    await msg.reply_text(base, disable_web_page_preview=True)


@Client.on_message(filters.command("ping") & filters.private)
async def cmd_ping(client: Client, msg: Message) -> None:
    if not user_replies_allowed(msg.from_user.id):
        return
    t0 = time.perf_counter()
    m = await msg.reply_text("🏓 Pinging...")
    ms = (time.perf_counter() - t0) * 1000
    uptime = format_duration(int(time.time() - runtime.bot_start_time))
    await m.edit_text(
        f"🏓 <b>Pong!</b> <code>{ms:.1f} ms</code>\n"
        f"⏱️ <b>Uptime:</b> <code>{uptime}</code>"
    )
    if db.get_settings().get("temp_msg_auto_delete", True):
        schedule_delete_msgs(client, msg.chat.id, [m.id, msg.id], 12)


@Client.on_message(filters.command("cancel") & filters.private)
async def cmd_cancel(client: Client, msg: Message) -> None:
    if not user_replies_allowed(msg.from_user.id):
        return
    settings = db.get_settings()
    state = USER_STATES.pop(msg.from_user.id, None)
    if state:
        data = state.get("data", {})
        cids = list(data.get("cleanup_ids", []))
        if data.get("prompt_id"):
            cids.append(data["prompt_id"])
        if cids:
            await delete_message_ids(client, msg.chat.id, cids)
        if settings.get("cancel_msg_enabled", True):
            cancel_txt = settings.get("cancel_msg", Script.CANCEL_MSG_TXT)
            await reply_temp(client, msg, cancel_txt, delay=5, delete_user_msg=True)
        else:
            await safe_delete_msg(msg)
    else:
        if settings.get("cancel_msg_enabled", True):
            await reply_temp(
                client, msg, "ℹ️ Nothing active to cancel.", delay=4, delete_user_msg=True
            )
        else:
            await safe_delete_msg(msg)
