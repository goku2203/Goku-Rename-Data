# VIP / Premium Users System (/addpro, /delpro, /prolist, /myplan)

import time

from pyrogram import Client, filters
from pyrogram.types import Message

from helper.database import db
from helper.utils import (
    format_duration,
    is_admin,
    parse_duration,
    reply_temp,
    send_log,
    user_replies_allowed,
)


async def build_plan_text(user_id: int) -> str:
    if is_admin(user_id):
        return (
            "🪪 <b>Your Plan Status</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "👑 <b>Plan:</b> <code>Bot Admin (Unlimited)</code>\n"
            "⚡ <b>Perks:</b> No Shortener, No Verification, Full Access!"
        )

    user_doc = await db.get_user(user_id)
    pro_until = float(user_doc.get("pro_until", 0))
    now = time.time()
    if pro_until > now:
        rem = int(pro_until - now)
        rem_str = "Lifetime ♾️" if rem > 86400 * 365 * 10 else format_duration(rem)
        return (
            "🪪 <b>Your Plan Status</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "💎 <b>Plan:</b> <code>VIP Pro Member</code>\n"
            f"⏳ <b>Remaining:</b> <code>{rem_str}</code>\n"
            "⚡ <b>Perks:</b> Instant Direct Downloads (No Shortener / Verification!)"
        )

    return (
        "🪪 <b>Your Plan Status</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "🆓 <b>Plan:</b> <code>Free Plan</code>\n"
        "💡 <i>Contact Admin to upgrade to VIP Pro for instant ad-free downloads!</i>"
    )


@Client.on_message(filters.command("myplan") & filters.private)
async def cmd_myplan(client: Client, msg: Message) -> None:
    if not user_replies_allowed(msg.from_user.id):
        return
    txt = await build_plan_text(msg.from_user.id)
    await msg.reply_text(txt)


@Client.on_message(filters.command("addpro") & filters.private)
async def cmd_addpro(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    parts = (msg.text or "").split()
    if len(parts) < 3 or not parts[1].isdigit():
        await reply_temp(
            client,
            msg,
            "💎 <b>Usage:</b> <code>/addpro &lt;user_id&gt; &lt;duration&gt;</code>\n"
            "Examples: <code>/addpro 123456789 7d</code>, <code>1mo</code>, <code>12h</code>, <code>lifetime</code>",
            delay=10,
        )
        return

    uid = int(parts[1])
    secs = parse_duration(parts[2])
    if not secs:
        await reply_temp(client, msg, "❌ Invalid duration! Use <code>12h</code>, <code>7d</code>, <code>1mo</code>, or <code>lifetime</code>.")
        return

    await db.set_pro(uid, secs)
    dur_lbl = "Lifetime" if secs > 86400 * 365 * 10 else format_duration(secs)
    await msg.reply_text(f"✅ User <code>{uid}</code> upgraded to <b>VIP Pro</b> for <b>{dur_lbl}</b>!")
    await send_log(client, f"💎 <b>VIP Pro Added:</b> <code>{uid}</code> ({dur_lbl})")
    try:
        await client.send_message(
            uid,
            f"🎉 <b>Congratulations!</b>\nYou have been upgraded to <b>VIP Pro</b> for <b>{dur_lbl}</b>!",
        )
    except Exception:
        pass


@Client.on_message(filters.command("delpro") & filters.private)
async def cmd_delpro(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    parts = (msg.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await reply_temp(client, msg, "Usage: <code>/delpro &lt;user_id&gt;</code>")
        return
    uid = int(parts[1])
    await db.remove_pro(uid)
    await msg.reply_text(f"🗑️ Removed VIP Pro from <code>{uid}</code>.")


@Client.on_message(filters.command("prolist") & filters.private)
async def cmd_prolist(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    pros = await db.get_pro_users()
    if not pros:
        await reply_temp(client, msg, "ℹ️ No active VIP Pro users.")
        return
    now = time.time()
    lines = ["💎 <b>Active VIP Pro Users:</b>", "━━━━━━━━━━━━━━━━━━━━"]
    for p in pros[:50]:
        rem = int(float(p["pro_until"]) - now)
        rem_lbl = "Lifetime" if rem > 86400 * 365 * 10 else format_duration(rem)
        lines.append(f"• <code>{p['user_id']}</code> — {rem_lbl}")
    await msg.reply_text("\n".join(lines))
