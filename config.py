# Configuration & Default Settings Schema (100% live-editable via /settings)

import logging
import os
import sys
from typing import Any, Dict

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from script import Script

logger = logging.getLogger("FileStoreBot.Config")


def _safe_int(key: str, default: int = 0) -> int:
    raw = os.environ.get(key, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        logger.error("Invalid integer for %s: %r", key, raw)
        return default


class Config:
    API_ID: int = _safe_int("API_ID", 0)
    API_HASH: str = os.environ.get("API_HASH", "").strip()
    BOT_TOKEN: str = os.environ.get("BOT_TOKEN", "").strip()
    OWNER_ID: int = _safe_int("OWNER_ID", 0)
    DB_CHANNEL_ID: int = _safe_int("DB_CHANNEL_ID", 0)
    LOG_CHANNEL_ID: int = _safe_int("LOG_CHANNEL_ID", 0)
    MONGO_URI: str = os.environ.get("MONGO_URI", "").strip()
    DB_NAME: str = os.environ.get("DB_NAME", "UltraFileStoreBot").strip() or "UltraFileStoreBot"
    PORT: int = _safe_int("PORT", 8080)
    WORKERS: int = _safe_int("WORKERS", 32)
    SQLITE_PATH: str = os.environ.get("SQLITE_PATH", "filestore.db")

    @classmethod
    def validate(cls) -> None:
        missing = []
        if not cls.API_ID:
            missing.append("API_ID")
        if not cls.API_HASH:
            missing.append("API_HASH")
        if not cls.BOT_TOKEN:
            missing.append("BOT_TOKEN")
        if not cls.OWNER_ID:
            missing.append("OWNER_ID")
        if not cls.DB_CHANNEL_ID:
            missing.append("DB_CHANNEL_ID")
        if missing:
            logger.critical("Missing required env vars: %s", ", ".join(missing))
            sys.exit(1)


DEFAULT_SETTINGS: Dict[str, Any] = {
    "start_text": Script.START_TXT,
    "start_pic": "",
    "about_text": Script.ABOUT_TXT,
    "help_text": Script.HELP_TXT,
    "admin_text": Script.ADMIN_TXT,
    "force_sub_text": Script.FORCE_SUB_TXT,
    "force_sub_pic": "",
    "force_sub_channels": [],
    "fsub_auto_delete": True,

    "auto_delete": True,
    "auto_delete_time": 600,
    "auto_delete_msg": Script.AUTO_DELETE_MSG_TXT,
    "after_delete_enabled": False,
    "after_delete_msg": Script.AFTER_DELETE_MSG_TXT,
    "verify_success_auto_delete": True,
    "verify_success_delete_time": 15,
    "settings_auto_delete": True,
    "settings_delete_time": 5,
    "temp_msg_auto_delete": True,

    "cancel_msg_enabled": True,
    "cancel_msg": Script.CANCEL_MSG_TXT,

    "protect_content": False,
    "use_custom_caption": False,
    "custom_caption": Script.CUSTOM_CAPTION_TXT,
    "public_mode": False,
    "user_reply_enabled": False,
    "auto_channel_button": False,
    "pro_bypass_fsub": False,
    "log_channel_id": Config.LOG_CHANNEL_ID,

    "maintenance_mode": False,
    "maintenance_msg": Script.MAINTENANCE_MSG_TXT,
    "show_btn_myplan": True,
    "show_btn_about": True,
    "show_btn_help": True,
    "show_btn_admin": True,

    "shortener_enabled": False,
    "shortener_mode": "direct",
    "shortener_domain": "",
    "shortener_api": "",
    "fast_verify_pool": True,
    "verify_expire": 43200,
    "tutorial_url": "",

    "template_qualities": ["480p", "720p", "1080p"],
    "template_header": "🎬 <b>{title}</b>\n━━━━━━━━━━━━━━━━━━━━",
    "template_row": "📀 <b>{quality}:</b> <a href='{link}'>📥 Download Now</a>",
    "template_footer": "━━━━━━━━━━━━━━━━━━━━\n⚡ <b>Fast Direct Telegram Files!</b>",
    "template_button_mode": False,
    "auto_shorten_template": True,

    "admins": [],
}
