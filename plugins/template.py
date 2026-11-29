# Quality Post Template Builder (/post, /template) — 480p / 720p / 1080p
# Auto-deletes uploaded files immediately, generates links in parallel & warms Turbo Pool!

import asyncio
import html
import logging
import secrets
from typing import Dict, List, Tuple

from pyrogram import Client, filters
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from config import DEFAULT_SETTINGS
from helper.database import db
from helper.utils import (
    USER_STATES,
    delete_message_ids,
    encode_b64,
    generate_bot_link,
    is_admin,
    refill_verify_pool,
    reply_temp,
    safe_delete_msg,
    safe_edit,
    safe_edit_message,
    schedule_delete_msgs,
    store_message_in_db_channel,
)

logger = logging.getLogger("FileStoreBot.Template")


def build_template_dashboard(user_id: int) -> Tuple[str, InlineKeyboardMarkup]:
    state = USER_STATES.get(user_id, {})
    data = state.get("data", {})
    title = data.get("title", "Untitled")
    has_poster = bool(data.get("poster"))
    slots: Dict[str, List[int]] = data.get("slots", {})
    active_q = data.get("active_quality")
    qualities = db.get_settings().get("template_qualities", ["480p", "720p", "1080p"])
    all_qualities = list(dict.fromkeys(list(qualities) + list(slots.keys())))

    lines = [
        "🎬 <b>Post Template Builder</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"📌 <b>Title:</b> {html.escape(title)}",
        f"🖼️ <b>Poster:</b> {'✅ Attached' if has_poster else '❌ None'}",
        "",
        "📂 <b>Quality Slots:</b>",
    ]
    for q in all_qualities:
        cnt = len(slots.get(q, []))
        marker = "👈 <b>ACTIVE (Send files now!)</b>" if q == active_q else ""
        st = f"✅ ({cnt} file{'s' if cnt != 1 else ''})" if cnt else "⬜ Empty"
        lines.append(f"  • <b>{html.escape(q)}:</b> {st} {marker}")

    if active_q:
        lines.append(
            f"\n📤 <i>Send files now for <b>{html.escape(active_q)}</b> (auto-deleted after saving)!</i>"
        )
    else:
        lines.append("\n👇 <i>Tap a quality button below, then send file(s) for it!</i>")

    buttons = []
    row = []
    for q in all_qualities:
        cnt = len(slots.get(q, []))
        prefix = "🟢 " if q == active_q else ("✅ " if cnt else "➕ ")
        row.append(InlineKeyboardButton(f"{prefix}{q}", callback_data=f"tpl:sel:{q}"))
        if len(row) == 3:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)

    buttons.append(
        [
            InlineKeyboardButton("✨ Custom Quality", callback_data="tpl:add_custom"),
            InlineKeyboardButton("🖼️ Poster", callback_data="tpl:ask_poster"),
        ]
    )
    buttons.append(
        [
            InlineKeyboardButton("🚀 Generate Post", callback_data="tpl:finish"),
            InlineKeyboardButton("🗑️ Cancel", callback_data="tpl:cancel"),
        ]
    )
    return "\n".join(lines), InlineKeyboardMarkup(buttons)


@Client.on_message(filters.command(["post", "template"]) & filters.private)
async def cmd_post_builder(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    p = await msg.reply_text(
        "🎬 <b>Post Template Builder Started!</b>\n\n"
        "✏️ Send the <b>Movie / File Title</b> (or send a Poster Photo with Title as caption).\n"
        "<i>Type /cancel anytime to abort.</i>"
    )
    USER_STATES[msg.from_user.id] = {
        "mode": "tpl_title",
        "data": {
            "title": "",
            "poster": "",
            "slots": {},
            "active_quality": None,
            "cleanup_ids": [p.id],
            "dash_chat_id": None,
            "dash_msg_id": None,
        },
    }
    if db.get_settings().get("temp_msg_auto_delete", True):
        await safe_delete_msg(msg)


async def generate_final_template_post(client: Client, chat_id: int, user_id: int) -> None:
    state = USER_STATES.pop(user_id, None)
    if not state:
        return
    data = state["data"]
    cids = list(data.get("cleanup_ids", []))
    if data.get("dash_msg_id"):
        cids.append(data["dash_msg_id"])
    if cids:
        await delete_message_ids(client, chat_id, cids)

    slots: Dict[str, List[int]] = data.get("slots", {})
    filled = {q: ids for q, ids in slots.items() if ids}
    if not filled:
        m = await client.send_message(chat_id, "⚠️ <b>No files added!</b> Builder closed.")
        schedule_delete_msgs(client, chat_id, [m.id], 6)
        return

    settings = db.get_settings()
    allow_sh = bool(settings.get("auto_shorten_template", True))
    title = html.escape(data.get("title", "Untitled"))

    header_tpl = settings.get("template_header", DEFAULT_SETTINGS["template_header"])
    row_tpl = settings.get("template_row", DEFAULT_SETTINGS["template_row"])
    footer_tpl = settings.get("template_footer", DEFAULT_SETTINGS["template_footer"])
    btn_mode = bool(settings.get("template_button_mode", False))

    try:
        header = header_tpl.format(title=title)
    except Exception:
        header = f"🎬 <b>{title}</b>"

    rows_text: List[str] = []
    inline_buttons: List[List[InlineKeyboardButton]] = []
    btn_row: List[InlineKeyboardButton] = []

    async def _build_slot(quality: str, msg_ids: List[int]) -> Tuple[str, str]:
        if len(msg_ids) == 1:
            payload = f"get_{encode_b64(str(msg_ids[0]))}"
            await db.save_link(payload, "single", msg_ids, user_id)
        else:
            payload = f"bat_{secrets.token_urlsafe(7).replace('-', '').replace('_', '')[:10]}"
            await db.save_link(payload, "batch_list", msg_ids, user_id)
        primary_url, _, _ = await generate_bot_link(payload, allow_direct_shorten=allow_sh)
        return quality, primary_url

    built_slots = await asyncio.gather(
        *[_build_slot(q, ids) for q, ids in filled.items()]
    )

    for quality, primary_url in built_slots:
        if btn_mode:
            btn_row.append(InlineKeyboardButton(f"📥 {quality}", url=primary_url))
            if len(btn_row) == 2:
                inline_buttons.append(btn_row)
                btn_row = []
        else:
            try:
                rows_text.append(
                    row_tpl.format(quality=html.escape(quality), link=primary_url)
                )
            except Exception:
                rows_text.append(
                    f"📀 <b>{html.escape(quality)}:</b> <a href='{primary_url}'>Download</a>"
                )

    if btn_row:
        inline_buttons.append(btn_row)

    asyncio.create_task(refill_verify_pool())

    parts = [header]
    if rows_text:
        parts.append("\n".join(rows_text))
    if footer_tpl:
        parts.append(footer_tpl)
    final_text = "\n\n".join(parts)

    rm = InlineKeyboardMarkup(inline_buttons) if inline_buttons else None
    poster = data.get("poster", "")

    ready_note = await client.send_message(
        chat_id, "🎉 <b>Formatted Post Ready!</b> Forward below to your channel:"
    )
    if db.get_settings().get("temp_msg_auto_delete", True):
        schedule_delete_msgs(client, chat_id, [ready_note.id], 10)

    if poster:
        try:
            await client.send_photo(
                chat_id=chat_id, photo=poster, caption=final_text, reply_markup=rm
            )
            return
        except Exception as exc:
            logger.warning("Poster send failed: %s", exc)

    await client.send_message(
        chat_id=chat_id, text=final_text, reply_markup=rm, disable_web_page_preview=True
    )


@Client.on_callback_query(filters.regex(r"^tpl:"))
async def template_callbacks(client: Client, cb: CallbackQuery) -> None:
    user_id = cb.from_user.id
    if not is_admin(user_id):
        await cb.answer("🔒 Admin only!", show_alert=True)
        return
    data = cb.data

    if data == "tpl:start_new":
        await cb.answer()
        p = await cb.message.reply_text(
            "🎬 <b>Post Template Builder Started!</b>\n\n"
            "✏️ Send the <b>Movie / File Title</b> (or Poster Photo with Title caption).\n"
            "<i>Type /cancel to abort.</i>"
        )
        USER_STATES[user_id] = {
            "mode": "tpl_title",
            "data": {
                "title": "",
                "poster": "",
                "slots": {},
                "active_quality": None,
                "cleanup_ids": [p.id],
                "dash_chat_id": None,
                "dash_msg_id": None,
            },
        }
        return

    if data.startswith("tpl:sel:"):
        q = data.split(":", 2)[2]
        state = USER_STATES.get(user_id)
        if not state or state.get("mode") != "tpl_collect":
            await cb.answer("Session expired. Use /post", show_alert=True)
            return
        state["data"]["active_quality"] = q
        state["data"]["dash_chat_id"] = cb.message.chat.id
        state["data"]["dash_msg_id"] = cb.message.id
        t, kb = build_template_dashboard(user_id)
        await safe_edit(cb, t, kb)
        await cb.answer(f"Selected {q} — send files now!")
        return

    if data == "tpl:add_custom":
        state = USER_STATES.get(user_id)
        if not state or state.get("mode") != "tpl_collect":
            await cb.answer("Session expired.", show_alert=True)
            return
        state["mode"] = "tpl_custom_quality"
        await cb.answer()
        p = await cb.message.reply_text("✨ Send your <b>Custom Quality Label</b> (e.g. <code>4K UHD</code>):")
        state["data"].setdefault("cleanup_ids", []).append(p.id)
        return

    if data == "tpl:ask_poster":
        state = USER_STATES.get(user_id)
        if not state or state.get("mode") != "tpl_collect":
            await cb.answer("Session expired.", show_alert=True)
            return
        state["mode"] = "tpl_poster"
        await cb.answer()
        p = await cb.message.reply_text("🖼️ Send a <b>Poster Photo</b> (or Image URL):")
        state["data"].setdefault("cleanup_ids", []).append(p.id)
        return

    if data == "tpl:finish":
        await cb.answer("Building post...")
        await generate_final_template_post(client, cb.message.chat.id, user_id)
        return

    if data == "tpl:cancel":
        state = USER_STATES.pop(user_id, None)
        if state and state.get("data", {}).get("cleanup_ids"):
            await delete_message_ids(client, cb.message.chat.id, state["data"]["cleanup_ids"])
        await safe_delete_msg(cb.message)
        await cb.answer("Cancelled")


async def handle_template_state(client: Client, msg: Message, state: dict) -> None:
    user_id = msg.from_user.id
    mode = state["mode"]
    data = state["data"]

    async def _refresh_dash() -> None:
        t, kb = build_template_dashboard(user_id)
        d_chat = data.get("dash_chat_id")
        d_msg = data.get("dash_msg_id")
        updated = False
        if d_chat and d_msg:
            updated = await safe_edit_message(client, d_chat, d_msg, False, t, kb)
        if not updated:
            sent = await client.send_message(msg.chat.id, t, reply_markup=kb)
            data["dash_chat_id"] = sent.chat.id
            data["dash_msg_id"] = sent.id

    if mode == "tpl_title":
        title = (msg.text or msg.caption or "").strip()
        if not title:
            await reply_temp(client, msg, "❌ Please send a text title.", delete_user_msg=True)
            return
        data["title"] = title
        if msg.photo:
            data["poster"] = msg.photo.file_id
        state["mode"] = "tpl_collect"
        cids = data.get("cleanup_ids", []) + [msg.id]
        data["cleanup_ids"] = []
        await delete_message_ids(client, msg.chat.id, cids)
        await _refresh_dash()
        return

    if mode == "tpl_custom_quality":
        q = (msg.text or "").strip()
        if not q:
            await reply_temp(client, msg, "❌ Send a valid quality label.", delete_user_msg=True)
            return
        data["active_quality"] = q
        data["slots"].setdefault(q, [])
        state["mode"] = "tpl_collect"
        cids = data.get("cleanup_ids", []) + [msg.id]
        data["cleanup_ids"] = []
        await delete_message_ids(client, msg.chat.id, cids)
        await _refresh_dash()
        return

    if mode == "tpl_poster":
        if msg.photo:
            data["poster"] = msg.photo.file_id
        elif msg.text and msg.text.startswith("http"):
            data["poster"] = msg.text.strip()
        else:
            await reply_temp(client, msg, "❌ Send a Photo or Image URL.", delete_user_msg=True)
            return
        state["mode"] = "tpl_collect"
        cids = data.get("cleanup_ids", []) + [msg.id]
        data["cleanup_ids"] = []
        await delete_message_ids(client, msg.chat.id, cids)
        await _refresh_dash()
        return

    if mode == "tpl_collect":
        active_q = data.get("active_quality")
        if not active_q:
            await reply_temp(
                client, msg, "👆 Tap a quality button (e.g. <b>480p / 720p / 1080p</b>) first!", delete_user_msg=True
            )
            return
        db_id = await store_message_in_db_channel(client, msg)
        data["slots"].setdefault(active_q, []).append(db_id)
        await safe_delete_msg(msg)
        await _refresh_dash()
