# UltraFileStoreBot v2.3 Pro — Customizable Text & Button Script
# Edit any message or button label here easily! HTML tags supported.


class Script:
    START_TXT = (
        "👋 <b>Hello {mention}!</b>\n\n"
        "⚡ I am an <b>Ultra-Fast File Store Bot</b>.\n"
        "Click any file link to receive your files instantly!"
    )

    ABOUT_TXT = (
        "ℹ️ <b>About This Bot</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "🤖 <b>Bot:</b> @{bot_username}\n"
        "⚡ <b>Version:</b> <code>v2.3 Pro</code>\n"
        "🚀 <b>Server:</b> <code>High-Speed Cloud</code>\n"
        "💻 <b>Language:</b> <code>Python 3</code>\n"
        "🛡️ <b>Status:</b> <code>Online 24x7</code>"
    )

    HELP_TXT = (
        "📚 <b>How to Use This Bot</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "1️⃣ Click any shared file or batch link.\n"
        "2️⃣ Join required channel(s) if prompted.\n"
        "3️⃣ Forward received files to <b>Saved Messages</b> before auto-delete!"
    )

    ADMIN_TXT = (
        "👨‍💻 <b>Admin &amp; Support</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Need help, VIP Pro access, or facing any issue?\n"
        "Contact the Bot Owner directly!"
    )

    FORCE_SUB_TXT = (
        "🔒 <b>Access Restricted!</b>\n\n"
        "Please join / request our required channel(s) below to unlock your files, "
        "then tap <b>🔄 Try Again</b>."
    )

    AUTO_DELETE_MSG_TXT = (
        "⏳ <b>Important Notice:</b>\n"
        "These file(s) will be automatically deleted in <b>{time}</b>.\n"
        "📌 <i>Forward them to your Saved Messages now!</i>"
    )

    AFTER_DELETE_MSG_TXT = (
        "🗑️ <b>Files Deleted!</b>\n\n"
        "Your files were removed automatically. Click below to get them again."
    )

    CUSTOM_CAPTION_TXT = (
        "📁 <b>{filename}</b>\n"
        "💾 <b>Size:</b> <code>{filesize}</code>"
    )

    CANCEL_MSG_TXT = "🚫 <b>Active action cancelled.</b>"

    MAINTENANCE_MSG_TXT = (
        "🔧 <b>Bot is currently under quick maintenance.</b>\n"
        "Please try again in a few minutes!"
    )

    VERIFY_REQ_TXT = (
        "🔐 <b>Verification Required!</b>\n\n"
        "Complete a quick 1-step verification to unlock "
        "<b>unlimited fast downloads for {expire}</b>!"
    )

    VERIFY_PER_LINK_REQ_TXT = (
        "🔐 <b>Quick Link Verification!</b>\n\n"
        "Tap the button below to verify and unlock this file/batch instantly!"
    )

    VERIFY_SUCCESS_TXT = (
        "✅ <b>Verification Successful!</b>\n"
        "Unlimited fast access unlocked for <b>{expire}</b>."
    )

    VERIFY_PER_LINK_SUCCESS_TXT = (
        "✅ <b>Verified!</b> Delivering your file(s) now..."
    )

    BOT_STARTED_LOG_TXT = "✅ <b>Bot Started Successfully!</b>"

    NEW_USER_LOG_TXT = (
        "🆕 <b>New User Started Bot</b>\n"
        "👤 {mention} (<code>{user_id}</code>)\n"
        "🔖 Username: {username}"
    )

    BTN_MY_PLAN = "🪪 My Plan"
    BTN_ABOUT = "ℹ️ About"
    BTN_HELP = "📚 Help"
    BTN_ADMIN = "👨‍💻 Admin"
    BTN_BACK = "⬅️ Back"
    BTN_CLOSE = "❌ Close"
