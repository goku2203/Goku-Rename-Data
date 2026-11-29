# Full Live Custom /settings Panel (Zero-Restart Control)

import asyncio
import html
import logging
import time
from typing import Dict, Optional, Tuple

from pyrogram import Client, filters
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from config import Config
from helper.database import db
from helper.utils import (
    INVITE_LINK_CACHE,
    USER_STATES,
    VERIFY_POOL,
    VERIFY_POOL_SIZE,
    clear_verify_pool,
    delete_message_ids,
    format_duration,
    get_log_channel_id,
    is_admin,
    normalize_fsub_channels,
    refill_verify_pool,
    reply_temp,
    runtime,
    safe_delete_msg,
    safe_edit,
    safe_edit_message,
    schedule_delete_msgs,
    shorten_url,
)
from script import Script

logger = logging.getLogger("FileStoreBot.Settings")

SHORTENER_MODE_LABELS = {
    "direct": "DIRECT",
    "per_link": "PER-LINK VERIFY",
    "verify": "UNLIMITED PASS",
}

EDIT_PROMPTS: Dict[str, str] = {
    "auto_delete_time": "⏲️ Send <b>File Auto-Delete Timer in seconds</b> (e.g. <code>300</code> = 5m, <code>600</code> = 10m):",
    "verify_success_delete_time": "⏲️ Send <b>Verify Success Auto-Delete Timer in seconds</b> (e.g. <code>10</code>, <code>15</code>):",
    "settings_delete_time": "⏲️ Send <b>Settings Saved Toast Auto-Delete Timer in seconds</b> (e.g. <code>3</code>, <code>5</code>):",
    "auto_delete_msg": "✏️ Send new <b>Auto-Delete Warning Message</b> (use <code>{time}</code>):",
    "after_delete_msg": "✏️ Send new <b>After-Delete Message</b> (HTML allowed):",
    "cancel_msg": "✏️ Send new <b>Custom Cancel Message</b> (shown when /cancel is clicked):",
    "maintenance_msg": "🔧 Send new <b>Maintenance Mode Message</b> (shown to users when Maintenance is ON):",
    "shortener_domain": "🌐 Send your <b>Shortener Domain</b> (e.g. <code>gplinks.com</code>):",
    "shortener_api": "🔑 Send your <b>Shortener API Key</b>:",
    "verify_expire": "⏳ Send <b>Unlimited Pass Duration in seconds</b> (e.g. <code>43200</code> = 12h):",
    "tutorial_url": "📺 Send <b>Tutorial URL</b> (https://...) or <code>none</code> to clear:",
    "start_text": "✏️ Send new <b>Start Message</b> (placeholders: <code>{mention}</code>, <code>{first}</code>, <code>{id}</code>):",
    "start_pic": "🖼️ Send a <b>Photo</b> or Image URL for Start Welcome Photo:",
    "about_text": "✏️ Send new <b>About Page Text</b> (HTML allowed):",
    "help_text": "✏️ Send new <b>Help Page Text</b> (HTML allowed):",
    "admin_text": "✏️ Send new <b>Admin Contact Page Text</b> (HTML allowed):",
    "force_sub_text": "✏️ Send new <b>Force-Sub Message</b> (HTML allowed):",
    "force_sub_pic": "🖼️ Send a <b>Photo</b> or Image URL for Force-Sub Banner Image:",
    "custom_caption": "✏️ Send new <b>Custom Caption</b> (<code>{filename}</code>, <code>{filesize}</code>, <code>{caption}</code>):",
    "add_quality": "➕ Send new <b>Quality Label</b> (e.g. <code>4K</code>, <code>HDRip</code>):",
    "rem_quality": "➖ Send exact <b>Quality Label</b> to remove (e.g. <code>480p</code>):",
    "template_header": "✏️ Send new <b>Template Header</b> (use <code>{title}</code>):",
    "template_row": "✏️ Send new <b>Template Row</b> (use <code>{quality}</code> &amp; <code>{link}</code>):",
    "template_footer": "✏️ Send new <b>Template Footer</b> (or <code>none</code> to clear):",
    "add_fsub": "📢 Send <b>Channel ID</b> (<code>-100...</code>) OR forward a post from that channel:",
    "log_channel_id": "📋 Send <b>Log Channel ID</b> (<code>-100...</code>), forward a post from it, or send <code>0</code> to disable:",
    "add_admin": "👤 Send numeric <b>User ID</b> to add as Admin:",
    "rem_admin": "👤 Send numeric <b>User ID</b> to remove from Admins:",
}


def render_settings_home() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    ad = "🟢 ON" if s["auto_delete"] else "🔴 OFF"
    sh = "🟢 ON" if s["shortener_enabled"] else "🔴 OFF"
    sh_mode = SHORTENER_MODE_LABELS.get(s.get("shortener_mode", "direct"), "DIRECT")
    ur = "🟢 ON" if s.get("user_reply_enabled", False) else "🔇 Silent"
    fsub_cnt = len(normalize_fsub_channels(s.get("force_sub_channels", [])))
    log_cid = get_log_channel_id()
    maint = "🔧 ON" if s.get("maintenance_mode", False) else "🟢 Live"

    text = (
        "⚙️ <b>UltraFileStoreBot v2.3 Master Panel</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"🚦 <b>Bot Status:</b> {maint} | <b>User Replies:</b> {ur}\n"
        f"⏱️ <b>File Auto-Delete:</b> {ad} (<code>{format_duration(s['auto_delete_time'])}</code>)\n"
        f"🔗 <b>URL Shortener:</b> {sh} (<code>{sh_mode}</code>)\n"
        f"📢 <b>Force-Sub Channels:</b> <code>{fsub_cnt}</code>\n"
        f"📋 <b>Log Channel:</b> <code>{log_cid if log_cid else 'Not Set'}</code>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Tap any section below to customize live:"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("⏱️ Auto-Delete", callback_data="set:autodelete"),
                InlineKeyboardButton("🔗 URL Shortener", callback_data="set:shortener"),
            ],
            [
                InlineKeyboardButton("📝 Messages & Pages", callback_data="set:messages"),
                InlineKeyboardButton("🎬 Templates", callback_data="set:templates"),
            ],
            [
                InlineKeyboardButton("📢 Force-Sub & Img", callback_data="set:fsub"),
                InlineKeyboardButton("👤 User Controls", callback_data="set:users"),
            ],
            [
                InlineKeyboardButton("🛡️ Admins & Logs", callback_data="set:security"),
            ],
            [
                InlineKeyboardButton(Script.BTN_BACK, callback_data="start:home"),
                InlineKeyboardButton(Script.BTN_CLOSE, callback_data="util:close"),
            ],
        ]
    )
    return text, kb


def render_autodelete_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    ad = "🟢 ON" if s["auto_delete"] else "🔴 OFF"
    after_st = "🟢 ON" if s.get("after_delete_enabled", False) else "🔇 Silent"
    vd = "🟢 ON" if s.get("verify_success_auto_delete", True) else "🔴 OFF"
    sd = "🟢 ON" if s.get("settings_auto_delete", True) else "🔴 OFF"
    fd = "🟢 ON" if s.get("fsub_auto_delete", True) else "🔴 OFF"
    td = "🟢 ON" if s.get("temp_msg_auto_delete", True) else "🔴 OFF"

    text = (
        "⏱️ <b>Full Auto-Delete Controls</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Delivered Files:</b> {ad} (<code>{format_duration(s['auto_delete_time'])}</code>)\n"
        f"• <b>After-Delete Msg &amp; Retry Btn:</b> {after_st}\n"
        f"• <b>Verify Success Msg:</b> {vd} (<code>{s.get('verify_success_delete_time', 15)}s</code>)\n"
        f"• <b>Settings Input &amp; Saved Msg:</b> {sd} (<code>{s.get('settings_delete_time', 5)}s</code>)\n"
        f"• <b>Force-Sub Join Cleanup:</b> {fd}\n"
        f"• <b>Temp / Notice Auto-Clean:</b> {td}"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(f"Files Auto-Del ({ad})", callback_data="tog:auto_delete"),
                InlineKeyboardButton("⏲️ File Timer", callback_data="edit:auto_delete_time"),
            ],
            [
                InlineKeyboardButton(f"After-Del Msg ({after_st})", callback_data="tog:after_delete_enabled"),
                InlineKeyboardButton("✏️ After-Del Txt", callback_data="edit:after_delete_msg"),
            ],
            [
                InlineKeyboardButton(f"Verify Success ({vd})", callback_data="tog:verify_success_auto_delete"),
                InlineKeyboardButton("⏲️ Verify Timer", callback_data="edit:verify_success_delete_time"),
            ],
            [
                InlineKeyboardButton(f"Settings Del ({sd})", callback_data="tog:settings_auto_delete"),
                InlineKeyboardButton("⏲️ Settings Timer", callback_data="edit:settings_delete_time"),
            ],
            [
                InlineKeyboardButton(f"FSub Auto-Del ({fd})", callback_data="tog:fsub_auto_delete"),
                InlineKeyboardButton(f"Temp Clean ({td})", callback_data="tog:temp_msg_auto_delete"),
            ],
            [InlineKeyboardButton("✏️ File Warning Message", callback_data="edit:auto_delete_msg")],
            [InlineKeyboardButton("⬅️ Back to Settings", callback_data="set:home")],
        ]
    )
    return text, kb


def render_shortener_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    status = "🟢 ENABLED" if s["shortener_enabled"] else "🔴 DISABLED"
    mode = s.get("shortener_mode", "direct")
    mode_label = SHORTENER_MODE_LABELS.get(mode, "DIRECT")
    fast_pool = "🟢 ON" if s.get("fast_verify_pool", True) else "🔴 OFF"
    domain = s.get("shortener_domain") or "Not Set"
    api = s.get("shortener_api", "")
    api_masked = f"{api[:4]}...{api[-4:]}" if len(api) > 8 else ("Set" if api else "Not Set")
    tut = s.get("tutorial_url") or "Not Set"

    text = (
        "🔗 <b>URL Shortener Controls (3 Modes + Turbo Pool)</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Status:</b> {status}\n"
        f"• <b>Active Mode:</b> <code>{mode_label}</code>\n"
        f"• <b>Turbo Verify Pool:</b> {fast_pool} (<code>{len(VERIFY_POOL)}/{VERIFY_POOL_SIZE} ready</code>)\n"
        "   ↳ <i>Pre-shortens verify links in background for 0ms instant verify!</i>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Domain:</b> <code>{html.escape(domain)}</code>\n"
        f"• <b>API Key:</b> <code>{html.escape(api_masked)}</code>\n"
        f"• <b>Unlimited Pass Expiry:</b> <code>{format_duration(int(s['verify_expire']))}</code>\n"
        f"• <b>Tutorial URL:</b> <code>{html.escape(tut)}</code>"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"Shortener ({'Turn OFF' if s['shortener_enabled'] else 'Turn ON'})",
                    callback_data="tog:shortener_enabled",
                ),
                InlineKeyboardButton(
                    f"⚡ Turbo Pool ({fast_pool})",
                    callback_data="tog:fast_verify_pool",
                ),
            ],
            [
                InlineKeyboardButton(
                    f"{'✅ ' if mode == 'direct' else ''}🔗 Direct",
                    callback_data="shmode:direct",
                ),
                InlineKeyboardButton(
                    f"{'✅ ' if mode == 'per_link' else ''}🎟️ Per-Link",
                    callback_data="shmode:per_link",
                ),
                InlineKeyboardButton(
                    f"{'✅ ' if mode == 'verify' else ''}♾️ Unlimited",
                    callback_data="shmode:verify",
                ),
            ],
            [
                InlineKeyboardButton("🌐 Set Domain", callback_data="edit:shortener_domain"),
                InlineKeyboardButton("🔑 Set API Key", callback_data="edit:shortener_api"),
            ],
            [
                InlineKeyboardButton("⏳ Pass Expiry", callback_data="edit:verify_expire"),
                InlineKeyboardButton("📺 Tutorial URL", callback_data="edit:tutorial_url"),
            ],
            [
                InlineKeyboardButton("🧪 Test API", callback_data="util:test_shortener"),
                InlineKeyboardButton("🔄 Warm Pool Now", callback_data="util:warm_pool"),
            ],
            [InlineKeyboardButton("⬅️ Back to Settings", callback_data="set:home")],
        ]
    )
    return text, kb


def render_messages_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    cap_st = "🟢 ON" if s["use_custom_caption"] else "🔴 OFF"
    pic_st = "✅ Set" if s.get("start_pic") else "❌ None"
    can_st = "🟢 ON" if s.get("cancel_msg_enabled", True) else "🔴 OFF"

    text = (
        "📝 <b>Messages, Pages &amp; Media</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Start Photo:</b> {pic_st}\n"
        f"• <b>Custom File Caption:</b> {cap_st}\n"
        f"• <b>/cancel Notice Msg:</b> {can_st}\n\n"
        "Edit any text below or customize defaults in <code>script.py</code>."
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✏️ Start Msg", callback_data="edit:start_text"),
                InlineKeyboardButton("🖼️ Start Photo", callback_data="edit:start_pic"),
            ],
            [
                InlineKeyboardButton("🗑️ Clear Start Pic", callback_data="clear:start_pic"),
                InlineKeyboardButton("✏️ About Page", callback_data="edit:about_text"),
            ],
            [
                InlineKeyboardButton("✏️ Help Page", callback_data="edit:help_text"),
                InlineKeyboardButton("✏️ Admin Page", callback_data="edit:admin_text"),
            ],
            [
                InlineKeyboardButton(f"Caption ({cap_st})", callback_data="tog:use_custom_caption"),
                InlineKeyboardButton("✏️ Edit Caption", callback_data="edit:custom_caption"),
            ],
            [
                InlineKeyboardButton(f"Cancel Msg ({can_st})", callback_data="tog:cancel_msg_enabled"),
                InlineKeyboardButton("✏️ Cancel Txt", callback_data="edit:cancel_msg"),
            ],
            [InlineKeyboardButton("⬅️ Back to Settings", callback_data="set:home")],
        ]
    )
    return text, kb


def render_templates_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    quals = s.get("template_qualities", [])
    btn_mode = "🔘 Buttons" if s.get("template_button_mode") else "🔗 Hyperlinks"
    auto_sh = "🟢 ON" if s.get("auto_shorten_template", True) else "🔴 OFF"

    text = (
        "🎬 <b>Quality Post Template Settings</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Qualities:</b> <code>{html.escape(', '.join(quals))}</code>\n"
        f"• <b>Link Style:</b> {btn_mode}\n"
        f"• <b>Auto-Shorten:</b> {auto_sh}\n\n"
        f"📌 <b>Header:</b> <code>{html.escape(s['template_header'])}</code>\n"
        f"📌 <b>Row:</b> <code>{html.escape(s['template_row'])}</code>\n"
        f"📌 <b>Footer:</b> <code>{html.escape(s['template_footer'])}</code>"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("➕ Add Quality", callback_data="edit:add_quality"),
                InlineKeyboardButton("➖ Remove Quality", callback_data="edit:rem_quality"),
            ],
            [
                InlineKeyboardButton("✏️ Header", callback_data="edit:template_header"),
                InlineKeyboardButton("✏️ Row", callback_data="edit:template_row"),
                InlineKeyboardButton("✏️ Footer", callback_data="edit:template_footer"),
            ],
            [
                InlineKeyboardButton(f"Style: {btn_mode}", callback_data="tog:template_button_mode"),
                InlineKeyboardButton(f"Shorten: {auto_sh}", callback_data="tog:auto_shorten_template"),
            ],
            [InlineKeyboardButton("🚀 Open Post Builder", callback_data="tpl:start_new")],
            [InlineKeyboardButton("⬅️ Back to Settings", callback_data="set:home")],
        ]
    )
    return text, kb


def render_fsub_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    channels = normalize_fsub_channels(s.get("force_sub_channels", []))
    pic_st = "✅ Set" if s.get("force_sub_pic") else "❌ None"
    ad_st = "🟢 ON" if s.get("fsub_auto_delete", True) else "🔴 OFF"

    lines = [
        "📢 <b>Force-Sub &amp; Join-Request Channels</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"• <b>Force-Sub Image:</b> {pic_st}",
        f"• <b>Auto-Delete on Join:</b> {ad_st}",
        "",
        f"<b>Active Channels ({len(channels)}):</b>",
    ]
    buttons = []
    if not channels:
        lines.append("  <i>No channels configured.</i>")
    for ch in channels:
        cid = ch["id"]
        mode_lbl = "🚪 Req-Join" if ch["req"] else "📢 Normal"
        lines.append(f"  • <code>{cid}</code> — {mode_lbl}")
        buttons.append(
            [
                InlineKeyboardButton(f"{cid} ({mode_lbl})", callback_data=f"fsub:tog:{cid}"),
                InlineKeyboardButton("🗑️", callback_data=f"fsub:del:{cid}"),
            ]
        )

    buttons.append(
        [
            InlineKeyboardButton("➕ Add Channel", callback_data="edit:add_fsub"),
            InlineKeyboardButton("✏️ Force-Sub Text", callback_data="edit:force_sub_text"),
        ]
    )
    buttons.append(
        [
            InlineKeyboardButton("🖼️ Set FSub Image", callback_data="edit:force_sub_pic"),
            InlineKeyboardButton("🗑️ Clear FSub Img", callback_data="clear:force_sub_pic"),
        ]
    )
    buttons.append([InlineKeyboardButton("⬅️ Back to Settings", callback_data="set:home")])
    return "\n".join(lines), InlineKeyboardMarkup(buttons)


def render_users_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    ur = "🟢 ON" if s.get("user_reply_enabled", False) else "🔇 Silent"
    pr = "🟢 ON" if s["protect_content"] else "🔴 OFF"
    pub = "🟢 Public" if s["public_mode"] else "🔒 Admins"
    maint = "🔧 ON" if s.get("maintenance_mode", False) else "🔴 OFF"
    pro_fsub = "🟢 ON" if s.get("pro_bypass_fsub") else "🔴 OFF"
    b_plan = "🟢" if s.get("show_btn_myplan", True) else "🔴"
    b_about = "🟢" if s.get("show_btn_about", True) else "🔴"
    b_help = "🟢" if s.get("show_btn_help", True) else "🔴"
    b_admin = "🟢" if s.get("show_btn_admin", True) else "🔴"

    text = (
        "👤 <b>User Experience Controls</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>User Replies / Reaction:</b> {ur}\n"
        f"• <b>Protect Content (No Forward):</b> {pr}\n"
        f"• <b>Maintenance Mode:</b> {maint}\n"
        f"• <b>Auto-Link Access:</b> {pub}\n"
        f"• <b>VIP FSub Bypass:</b> {pro_fsub}\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "🔘 <b>User /start Buttons Visibility:</b>\n"
        f"  {b_plan} My Plan  |  {b_about} About  |  {b_help} Help  |  {b_admin} Admin"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(f"User Replies ({ur})", callback_data="tog:user_reply_enabled"),
                InlineKeyboardButton(f"Protect ({pr})", callback_data="tog:protect_content"),
            ],
            [
                InlineKeyboardButton(f"Maintenance ({maint})", callback_data="tog:maintenance_mode"),
                InlineKeyboardButton("✏️ Maint Msg", callback_data="edit:maintenance_msg"),
            ],
            [
                InlineKeyboardButton(f"Auto-Link ({pub})", callback_data="tog:public_mode"),
                InlineKeyboardButton(f"VIP FSub Skip ({pro_fsub})", callback_data="tog:pro_bypass_fsub"),
            ],
            [
                InlineKeyboardButton(f"{b_plan} My Plan", callback_data="tog:show_btn_myplan"),
                InlineKeyboardButton(f"{b_about} About", callback_data="tog:show_btn_about"),
            ],
            [
                InlineKeyboardButton(f"{b_help} Help", callback_data="tog:show_btn_help"),
                InlineKeyboardButton(f"{b_admin} Admin", callback_data="tog:show_btn_admin"),
            ],
            [InlineKeyboardButton("⬅️ Back to Settings", callback_data="set:home")],
        ]
    )
    return text, kb


def render_security_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    ch_btn = "🟢 ON" if s.get("auto_channel_button") else "🔴 OFF"
    log_cid = get_log_channel_id()
    admins = s.get("admins", [])
    adm_list = ", ".join(str(a) for a in admins) if admins else "Owner Only"

    text = (
        "🛡️ <b>Admins, DB Automation &amp; Logs</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>DB Channel Auto-Button:</b> {ch_btn}\n"
        f"• <b>Log Channel ID:</b> <code>{log_cid if log_cid else 'Not Set'}</code>\n"
        f"• <b>Owner ID:</b> <code>{Config.OWNER_ID}</code>\n"
        f"• <b>Extra Admins:</b> <code>{adm_list}</code>"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(f"DB Auto-Btn ({ch_btn})", callback_data="tog:auto_channel_button"),
                InlineKeyboardButton("📋 Set Log Channel", callback_data="edit:log_channel_id"),
            ],
            [
                InlineKeyboardButton("➕ Add Admin", callback_data="edit:add_admin"),
                InlineKeyboardButton("➖ Remove Admin", callback_data="edit:rem_admin"),
            ],
            [InlineKeyboardButton("⬅️ Back to Settings", callback_data="set:home")],
        ]
    )
    return text, kb


def _menu_for_field(field: str) -> Tuple[str, InlineKeyboardMarkup]:
    if field in (
        "auto_delete_time",
        "verify_success_delete_time",
        "settings_delete_time",
        "auto_delete_msg",
        "after_delete_msg",
    ):
        return render_autodelete_menu()
    if field in ("shortener_domain", "shortener_api", "verify_expire", "tutorial_url"):
        return render_shortener_menu()
    if field in (
        "add_quality",
        "rem_quality",
        "template_header",
        "template_row",
        "template_footer",
    ):
        return render_templates_menu()
    if field in ("add_fsub", "force_sub_pic", "force_sub_text"):
        return render_fsub_menu()
    if field == "maintenance_msg":
        return render_users_menu()
    if field in ("add_admin", "rem_admin", "log_channel_id"):
        return render_security_menu()
    return render_messages_menu()


@Client.on_message(filters.command("settings") & filters.private)
async def cmd_settings(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    t, kb = render_settings_home()
    await msg.reply_text(t, reply_markup=kb)
    if db.get_settings().get("settings_auto_delete", True):
        await safe_delete_msg(msg)


@Client.on_callback_query(
    filters.regex(r"^(set:|tog:|clear:|edit:|fsub:|shmode:|util:)")
)
async def settings_callback_router(client: Client, cb: CallbackQuery) -> None:
    user_id = cb.from_user.id
    data = cb.data or ""

    if data == "util:close":
        USER_STATES.pop(user_id, None)
        await safe_delete_msg(cb.message)
        return

    if data == "util:cancel_edit":
        state = USER_STATES.pop(user_id, None)
        if state and state.get("data", {}).get("prompt_id"):
            await delete_message_ids(client, cb.message.chat.id, [state["data"]["prompt_id"]])
        await safe_delete_msg(cb.message)
        s = db.get_settings()
        if s.get("cancel_msg_enabled", True):
            toast = await cb.message.reply_text(s.get("cancel_msg", Script.CANCEL_MSG_TXT))
            schedule_delete_msgs(client, toast.chat.id, [toast.id], 4)
        await cb.answer("Cancelled")
        return

    if not is_admin(user_id):
        await cb.answer("🔒 Admin access required!", show_alert=True)
        return

    if data.startswith("shmode:"):
        new_mode = data.split(":", 1)[1]
        if new_mode in ("direct", "per_link", "verify"):
            await db.update_setting("shortener_mode", new_mode)
            if new_mode in ("per_link", "verify"):
                asyncio.create_task(refill_verify_pool())
            else:
                clear_verify_pool()
            await cb.answer(f"Mode set to {SHORTENER_MODE_LABELS[new_mode]}!")
            t, kb = render_shortener_menu()
            await safe_edit(cb, t, kb)
        return

    if data.startswith("fsub:tog:"):
        cid = int(data.split(":")[2])
        channels = normalize_fsub_channels(db.get_settings().get("force_sub_channels", []))
        for ch in channels:
            if ch["id"] == cid:
                ch["req"] = not ch["req"]
                INVITE_LINK_CACHE.pop((cid, True), None)
                INVITE_LINK_CACHE.pop((cid, False), None)
                break
        await db.update_setting("force_sub_channels", channels)
        await cb.answer("Switched channel mode!")
        t, kb = render_fsub_menu()
        await safe_edit(cb, t, kb)
        return

    if data.startswith("fsub:del:"):
        cid = int(data.split(":")[2])
        channels = [
            c
            for c in normalize_fsub_channels(db.get_settings().get("force_sub_channels", []))
            if c["id"] != cid
        ]
        await db.update_setting("force_sub_channels", channels)
        await cb.answer("Removed channel!")
        t, kb = render_fsub_menu()
        await safe_edit(cb, t, kb)
        return

    nav_map = {
        "set:home": render_settings_home,
        "set:autodelete": render_autodelete_menu,
        "set:shortener": render_shortener_menu,
        "set:messages": render_messages_menu,
        "set:templates": render_templates_menu,
        "set:fsub": render_fsub_menu,
        "set:users": render_users_menu,
        "set:security": render_security_menu,
    }
    if data in nav_map:
        t, kb = nav_map[data]()
        await safe_edit(cb, t, kb)
        await cb.answer()
        return

    if data.startswith("tog:"):
        key = data.split(":", 1)[1]
        s = db.get_settings()
        new_val = not bool(s.get(key, False))
        await db.update_setting(key, new_val)
        await cb.answer(f"Updated: {'ON' if new_val else 'OFF'}")

        if key in (
            "auto_delete",
            "after_delete_enabled",
            "verify_success_auto_delete",
            "settings_auto_delete",
            "fsub_auto_delete",
            "temp_msg_auto_delete",
        ):
            t, kb = render_autodelete_menu()
        elif key in ("shortener_enabled", "fast_verify_pool"):
            if db.get_settings().get("shortener_enabled") and db.get_settings().get("fast_verify_pool", True):
                asyncio.create_task(refill_verify_pool())
            else:
                clear_verify_pool()
            t, kb = render_shortener_menu()
        elif key in ("use_custom_caption", "cancel_msg_enabled"):
            t, kb = render_messages_menu()
        elif key in ("template_button_mode", "auto_shorten_template"):
            t, kb = render_templates_menu()
        elif key in (
            "user_reply_enabled",
            "protect_content",
            "maintenance_mode",
            "public_mode",
            "pro_bypass_fsub",
            "show_btn_myplan",
            "show_btn_about",
            "show_btn_help",
            "show_btn_admin",
        ):
            t, kb = render_users_menu()
        else:
            t, kb = render_security_menu()
        await safe_edit(cb, t, kb)
        return

    if data == "clear:start_pic":
        await db.update_setting("start_pic", "")
        await cb.answer("Start photo cleared!")
        t, kb = render_messages_menu()
        await safe_edit(cb, t, kb)
        return

    if data == "clear:force_sub_pic":
        await db.update_setting("force_sub_pic", "")
        await cb.answer("Force-Sub image cleared!")
        t, kb = render_fsub_menu()
        await safe_edit(cb, t, kb)
        return

    if data.startswith("edit:"):
        field = data.split(":", 1)[1]
        if field in ("add_admin", "rem_admin") and user_id != Config.OWNER_ID:
            await cb.answer("🔒 Only Owner can manage admins!", show_alert=True)
            return
        await cb.answer()
        prompt_kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("❌ Cancel", callback_data="util:cancel_edit")]]
        )
        prompt_msg = await cb.message.reply_text(
            f"{EDIT_PROMPTS.get(field, 'Send new value:')}\n\n<i>Tap Cancel or send /cancel to abort.</i>",
            reply_markup=prompt_kb,
        )
        USER_STATES[user_id] = {
            "mode": "edit_setting",
            "data": {
                "field": field,
                "prompt_id": prompt_msg.id,
                "panel_chat_id": cb.message.chat.id,
                "panel_msg_id": cb.message.id,
                "panel_is_media": bool(cb.message.media),
            },
        }
        return

    if data == "util:test_shortener":
        await cb.answer("Testing shortener...")
        test_url = f"https://t.me/{runtime.bot_username}?start=test_ping"
        short, ok = await shorten_url(test_url, force=True)
        txt = (
            f"✅ <b>Shortener Working!</b>\n🔗 Result: <code>{short}</code>"
            if ok
            else "❌ <b>Shortener Test Failed!</b> Check Domain &amp; API Key."
        )
        res_msg = await cb.message.reply_text(txt, disable_web_page_preview=True)
        if db.get_settings().get("temp_msg_auto_delete", True):
            schedule_delete_msgs(client, res_msg.chat.id, [res_msg.id], 15)
        return

    if data == "util:warm_pool":
        await cb.answer("⚡ Warming Turbo Verify Pool...")
        ready = await refill_verify_pool()
        t, kb = render_shortener_menu()
        await safe_edit(cb, t, kb)
        toast = await cb.message.reply_text(
            f"⚡ <b>Turbo Verify Pool Ready:</b> <code>{ready}/{VERIFY_POOL_SIZE}</code> instant links cached!"
        )
        schedule_delete_msgs(client, toast.chat.id, [toast.id], 6)
        return

    if data == "util:stats":
        await cb.answer()
        stats = await db.get_stats()
        uptime = format_duration(int(time.time() - runtime.bot_start_time))
        back_kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton(Script.BTN_BACK, callback_data="start:home")]]
        )
        await safe_edit(
            cb,
            "📊 <b>Live Statistics</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"👥 <b>Users:</b> <code>{stats['users']}</code>\n"
            f"💎 <b>VIP Pro:</b> <code>{stats['pro']}</code> | 🚫 <b>Banned:</b> <code>{stats['banned']}</code>\n"
            f"🔗 <b>Links:</b> <code>{stats['links']}</code> | 📥 <b>Deliveries:</b> <code>{stats['downloads']}</code>\n"
            f"⏱️ <b>Uptime:</b> <code>{uptime}</code>",
            back_kb,
        )


async def handle_setting_input(client: Client, msg: Message, state_data: dict) -> None:
    user_id = msg.from_user.id
    field = state_data["field"]
    prompt_id = state_data.get("prompt_id")
    panel_chat_id = state_data.get("panel_chat_id")
    panel_msg_id = state_data.get("panel_msg_id")
    panel_is_media = bool(state_data.get("panel_is_media", False))
    text_val = (msg.text or msg.caption or "").strip()
    auto_del = bool(db.get_settings().get("settings_auto_delete", True))
    del_sec = max(2, int(db.get_settings().get("settings_delete_time", 5)))

    async def _finish(confirm_txt: str) -> None:
        USER_STATES.pop(user_id, None)
        if auto_del:
            ids_to_del = [msg.id]
            if prompt_id:
                ids_to_del.append(prompt_id)
            await delete_message_ids(client, msg.chat.id, ids_to_del)

        t, kb = _menu_for_field(field)
        edited = False
        if panel_chat_id and panel_msg_id:
            edited = await safe_edit_message(
                client, panel_chat_id, panel_msg_id, panel_is_media, t, kb
            )
        if not edited:
            await client.send_message(msg.chat.id, t, reply_markup=kb)

        toast = await client.send_message(msg.chat.id, confirm_txt)
        if auto_del:
            schedule_delete_msgs(client, msg.chat.id, [toast.id], del_sec)

    async def _invalid(err_txt: str) -> None:
        await reply_temp(client, msg, err_txt, delay=5, delete_user_msg=auto_del)

    try:
        if field in ("start_pic", "force_sub_pic"):
            if msg.photo:
                await db.update_setting(field, msg.photo.file_id)
            elif text_val.startswith("http"):
                await db.update_setting(field, text_val)
            else:
                await _invalid("❌ Please send a valid Photo or Image URL.")
                return
            lbl = "Start Photo" if field == "start_pic" else "Force-Sub Image"
            await _finish(f"✅ <b>{lbl} updated!</b>")
            return

        if field in (
            "auto_delete_time",
            "verify_expire",
            "verify_success_delete_time",
            "settings_delete_time",
        ):
            min_v = 2 if field == "settings_delete_time" else (3 if field == "verify_success_delete_time" else 10)
            if not text_val.isdigit() or int(text_val) < min_v:
                await _invalid(f"❌ Send valid seconds (minimum {min_v}).")
                return
            await db.update_setting(field, int(text_val))
            await _finish(f"✅ Timer updated to <b>{format_duration(int(text_val))}</b>!")
            return

        if field in ("add_quality", "rem_quality"):
            quals = list(db.get_settings().get("template_qualities", []))
            if field == "add_quality":
                if text_val and text_val not in quals:
                    quals.append(text_val)
                    await db.update_setting("template_qualities", quals)
                    await _finish(f"✅ Added quality: <b>{html.escape(text_val)}</b>")
                else:
                    await _finish("⚠️ Quality already exists or empty.")
            else:
                if text_val in quals:
                    quals.remove(text_val)
                    await db.update_setting("template_qualities", quals)
                    await _finish(f"✅ Removed quality: <b>{html.escape(text_val)}</b>")
                else:
                    await _finish("❌ Quality not found.")
            return

        if field == "add_fsub":
            cid: Optional[int] = None
            if msg.forward_from_chat:
                cid = msg.forward_from_chat.id
            else:
                try:
                    cid = int(text_val)
                except ValueError:
                    await _invalid("❌ Send a valid numeric Channel ID (e.g. <code>-100...</code>).")
                    return
            channels = normalize_fsub_channels(db.get_settings().get("force_sub_channels", []))
            if not any(c["id"] == cid for c in channels):
                channels.append({"id": cid, "req": False})
                await db.update_setting("force_sub_channels", channels)
                await _finish(f"✅ Added Force-Sub channel: <code>{cid}</code>")
            else:
                await _finish("ℹ️ Channel already exists.")
            return

        if field == "log_channel_id":
            cid: Optional[int] = None
            if msg.forward_from_chat:
                cid = msg.forward_from_chat.id
            else:
                try:
                    cid = int(text_val)
                except ValueError:
                    await _invalid("❌ Send a valid numeric Channel ID (or <code>0</code> to disable).")
                    return
            await db.update_setting("log_channel_id", cid)
            await _finish(
                f"✅ Log Channel updated to <code>{cid}</code>!" if cid else "✅ Log Channel disabled!"
            )
            return

        if field in ("add_admin", "rem_admin"):
            try:
                tid = int(text_val)
            except ValueError:
                await _invalid("❌ Send a valid numeric Telegram User ID.")
                return
            admins = list(db.get_settings().get("admins", []))
            if field == "add_admin":
                if tid not in admins:
                    admins.append(tid)
                    await db.update_setting("admins", admins)
                await _finish(f"✅ Added Admin: <code>{tid}</code>")
            else:
                if tid in admins:
                    admins.remove(tid)
                    await db.update_setting("admins", admins)
                await _finish(f"✅ Removed Admin: <code>{tid}</code>")
            return

        if field in ("shortener_domain", "shortener_api", "tutorial_url"):
            val = "" if text_val.lower() == "none" else text_val
        elif field == "template_footer" and text_val.lower() == "none":
            val = ""
        else:
            val = msg.text.html if msg.text else text_val

        await db.update_setting(field, val)
        if field in ("shortener_domain", "shortener_api"):
            clear_verify_pool()
            asyncio.create_task(refill_verify_pool())
        await _finish("✅ <b>Setting saved successfully!</b>")
    except Exception as exc:
        logger.error("Setting update error (%s): %s", field, exc)
        await _invalid(f"❌ Error: <code>{html.escape(str(exc))}</code>")
