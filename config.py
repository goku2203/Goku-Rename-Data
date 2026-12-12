import os
import time


def env(key, default=""):
    return os.getenv(key, default).strip()


def integer(key, default=0):
    try:
        return int(env(key) or default)
    except ValueError:
        raise ValueError(f"{key} must be a number") from None


class Config:
    API_ID = integer("API_ID")
    API_HASH = env("API_HASH")
    BOT_TOKEN = env("BOT_TOKEN")
    BOT = None
    STRING_SESSION = env("STRING_SESSION")
    DB_NAME = env("DB_NAME") or "Auto_Rename_Bot"
    DB_URL = env("DB_URL")
    RKN_PIC = env("RKN_PIC", "https://files.catbox.moe/94kw2e.jpg")
    ADMIN = [
        int(item) if item.isdecimal() else item.lstrip("@")
        for item in env("ADMIN").split()
    ]
    LOG_CHANNEL = integer("LOG_CHANNEL")
    FORCE_SUB = env("FORCE_SUB").lstrip("@")
    if FORCE_SUB.lstrip("-").isdecimal():
        FORCE_SUB = int(FORCE_SUB)
    PORT = integer("PORT", 10000)
    BOT_UPTIME = time.time()
    BOT_UPLOAD_LIMIT = 2000 * 1024**2
    MAX_UPLOAD = BOT_UPLOAD_LIMIT * (2 if STRING_SESSION else 1)
    FREE_UPLOAD_LIMIT = 6 * 1024**3
    UPLOAD_LIMIT_MODE = True
    PREMIUM_MODE = True

    @classmethod
    def validate(cls):
        missing = [
            key
            for key in ("API_ID", "API_HASH", "BOT_TOKEN", "ADMIN", "DB_URL")
            if not getattr(cls, key)
        ]
        if missing:
            raise ValueError("Missing environment variables: " + ", ".join(missing))
        if cls.API_ID <= 0 or not 1 <= cls.PORT <= 65535:
            raise ValueError("Check API_ID and PORT")
        if not all(isinstance(uid, int) and uid > 0 for uid in cls.ADMIN):
            raise ValueError("ADMIN must contain space-separated numeric user IDs")
        if not cls.DB_URL.startswith(("mongodb://", "mongodb+srv://")):
            raise ValueError("DB_URL must be a MongoDB connection string")
        if cls.STRING_SESSION and not cls.LOG_CHANNEL:
            raise ValueError("Set a private LOG_CHANNEL for Premium uploads")
