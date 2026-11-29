# Admin Utilities: /stats, /broadcast, /pbroadcast (Pin), /ban, /unban, /banlist

import asyncio
import time

from pyrogram import Client, filters
from pyrogram.errors import FloodWait, InputUserDeactivated, UserIsBlocked
from pyrogram.types import Message

from helper.database import db
from helper.utils import format_duration, is_admin, reply_temp, runtime, send_log


@Client.on_message(filters.command("stats") & filters.private)
async def cmd_stats(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    s = await db.get_stats()
    uptime = format_duration(int(time.time() - runtime.bot_start_time))
    await msg.reply_text(
        "📊 <b>Bot Live Statistics</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"👥 <b>Total Users:</b> <code>{s['users']}</code>\n"
        f"💎 <b>VIP Pro Users:</b> <code>{s['pro']}</code>\n"
        f"🚫 <b>Banned Users:</b> <code>{s['banned']}</code>\n"
        f"🔗 <b>Stored Links:</b> <code>{s['links']}</code>\n"
        f"📥 <b>Total Deliveries:</b> <code>{s['downloads']}</code>\n"
        f"⏱️ <b>Uptime:</b> <code>{uptime}</code>"
    )


@Client.on_message(filters.command(["broadcast", "pbroadcast"]) & filters.private)
async def cmd_broadcast(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    if not msg.reply_to_message:
        await reply_temp(
            client,
            msg,
            "📢 Reply to any message with <code>/broadcast</code> (or <code>/pbroadcast</code> to auto-pin).",
        )
        return

    pin_msg = msg.command[0].lower() == "pbroadcast"
    user_ids = await db.get_all_user_ids()
    total = len(user_ids)
    status = await msg.reply_text(
        f"🚀 <b>{'Pin ' if pin_msg else ''}Broadcasting to {total} users...</b>"
    )

    sent = blocked = deleted = failed = 0
    t0 = time.time()

    for idx, uid in enumerate(user_ids, start=1):
        try:
            m = await msg.reply_to_message.copy(chat_id=uid)
            if pin_msg:
                try:
                    await m.pin(both_sides=True, disable_notification=True)
                except Exception:
                    pass
            sent += 1
        except FloodWait as fw:
            await asyncio.sleep(fw.value + 1)
            try:
                await msg.reply_to_message.copy(chat_id=uid)
                sent += 1
            except Exception:
                failed += 1
        except UserIsBlocked:
            blocked += 1
            await db.remove_user(uid)
        except InputUserDeactivated:
            deleted += 1
            await db.remove_user(uid)
        except Exception:
            failed += 1

        if idx % 25 == 0 or idx == total:
            try:
                await status.edit_text(
                    f"📢 <b>Progress:</b> <code>{idx}/{total}</code>\n"
                    f"✅ Sent: <code>{sent}</code> | 🚫 Blocked: <code>{blocked}</code>\n"
                    f"💀 Deleted: <code>{deleted}</code> | ⚠️ Failed: <code>{failed}</code>"
                )
            except Exception:
                pass
            await asyncio.sleep(0.5)

    elapsed = format_duration(int(time.time() - t0))
    await status.edit_text(
        f"✅ <b>Broadcast Completed in {elapsed}!</b>\n"
        f"👥 Total: <code>{total}</code> | ✅ Delivered: <code>{sent}</code>\n"
        f"🚫 Blocked: <code>{blocked}</code> | 💀 Deleted: <code>{deleted}</code> | ⚠️ Failed: <code>{failed}</code>"
    )


@Client.on_message(filters.command("ban") & filters.private)
async def cmd_ban(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    parts = (msg.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await reply_temp(client, msg, "Usage: <code>/ban &lt;user_id&gt;</code>")
        return
    uid = int(parts[1])
    if is_admin(uid):
        await reply_temp(client, msg, "❌ Cannot ban an admin!")
        return
    await db.set_ban(uid, True)
    await msg.reply_text(f"🚫 User <code>{uid}</code> has been banned.")
    await send_log(client, f"🚫 <b>User Banned:</b> <code>{uid}</code>")


@Client.on_message(filters.command("unban") & filters.private)
async def cmd_unban(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    parts = (msg.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await reply_temp(client, msg, "Usage: <code>/unban &lt;user_id&gt;</code>")
        return
    uid = int(parts[1])
    await db.set_ban(uid, False)
    await msg.reply_text(f"✅ User <code>{uid}</code> has been unbanned.")
    await send_log(client, f"✅ <b>User Unbanned:</b> <code>{uid}</code>")


@Client.on_message(filters.command("banlist") & filters.private)
async def cmd_banlist(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    banned = await db.get_banned_users()
    if not banned:
        await reply_temp(client, msg, "ℹ️ No banned users.")
        return
    lines = ["🚫 <b>Banned Users:</b>"] + [f"• <code>{u}</code>" for u in banned[:50]]
    await msg.reply_text("\n".join(lines))
