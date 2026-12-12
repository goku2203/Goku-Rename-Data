import asyncio
import datetime
import logging
import os
from contextlib import AsyncExitStack
from importlib import import_module
from logging.handlers import RotatingFileHandler

from config import Config

if __name__ == "__main__":
    try:
        Config.validate()
    except ValueError as exc:
        raise SystemExit(str(exc)) from None

from pyrogram import Client, errors, idle
from helper.database import goku_stark
from helper.utils import ACTIVE_TASKS
from plugins.file_rename import app
from web_server import start_web_server

# Only the rename bot handlers. FileStore modules use a different database API.
PLUGINS = [
    "force_sub",
    "cancel_task",
    "settings_backup",
    "poster",
    "admin_panel",
    "auto_rename",
    "settings",
    "dump",
    "post_forward",
    "thumb_and_cap",
    "file_rename",
    "url_uploader",
    "start_and_cb",
]
USAGE_INTERVAL = 240


async def _send_hours_alert(used_hours, alert_at, limit):
    left = max(limit - used_hours, 0)
    text = (
        "**\u26a0\ufe0f Render Free Hours Alert**\n\n"
        f"Intha month use aana hours: **{used_hours:.1f} / {limit:.0f}**\n"
        f"Meedham iruppadhu: **{left:.1f} hrs** (approx)\n\n"
        "Limit mudinja Render ella free service-um suspend pannidum. "
        "Render dashboard-la usage check pannunga.\n\n"
        "__Note: ithu bot-oda own counter (approx). Exact value Render dashboard > Billing-la paaru.__"
    )
    targets = set(Config.ADMIN) | (
        {Config.LOG_CHANNEL} if Config.LOG_CHANNEL else set()
    )
    for chat in targets:
        try:
            await Config.BOT.send_message(chat, text)
        except Exception as e:
            logging.error(f"Hours alert send failed for {chat}: {e}")


async def _track_hours():
    """Estimate elapsed runtime while the service is awake."""
    alert_at = float(os.environ.get("RENDER_HOURS_ALERT", "700"))
    limit = float(os.environ.get("RENDER_HOURS_LIMIT", "750"))
    others = int(os.environ.get("RENDER_OTHER_SERVICES", "0"))
    month = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m")
    meta = goku_stark.db.meta

    doc = await meta.find_one_and_update(
        {"_id": "render_hours", "month": month},
        {"$inc": {"seconds": USAGE_INTERVAL * (1 + others)}},
        return_document=True,
    )
    if doc is None:  # puthu month (illa first time) -> reset
        await meta.replace_one(
            {"_id": "render_hours"},
            {
                "_id": "render_hours",
                "month": month,
                "seconds": USAGE_INTERVAL * (1 + others),
                "alerted": False,
            },
            upsert=True,
        )
        doc = await meta.find_one({"_id": "render_hours"})

    used_hours = doc["seconds"] / 3600
    if used_hours >= alert_at and not doc.get("alerted"):
        await _send_hours_alert(used_hours, alert_at, limit)
        await meta.update_one({"_id": "render_hours"}, {"$set": {"alerted": True}})


async def track_usage():
    while True:
        await asyncio.sleep(USAGE_INTERVAL)
        try:
            await _track_hours()
        except Exception:
            logging.exception("Could not update the Render hours estimate")


def create_bot():
    # Pyrofork otherwise silently skips include entries with import errors.
    for plugin in PLUGINS:
        import_module(f"plugins.{plugin}")
    client = Client(
        "DigitalRenameBot",
        api_id=Config.API_ID,
        api_hash=Config.API_HASH,
        bot_token=Config.BOT_TOKEN,
        in_memory=True,
        workers=32,
        plugins={"root": "plugins", "include": PLUGINS},
        sleep_threshold=5,
        max_concurrent_transmissions=2,
    )
    client.uptime = Config.BOT_UPTIME
    client.premium = Config.PREMIUM_MODE
    client.uploadlimit = Config.UPLOAD_LIMIT_MODE
    return client


async def start_client(client):
    while True:
        try:
            await client.start()
            return
        except errors.FloodWait as exc:
            logging.warning("Telegram requested a %ss startup delay", exc.value)
            await asyncio.sleep(exc.value)


async def main():
    async with AsyncExitStack() as stack:
        stack.callback(goku_stark._client.close)
        runner = await start_web_server()
        stack.push_async_callback(runner.cleanup)
        await goku_stark.db.command("ping")
        bot = create_bot()
        if app is not None:
            await start_client(app)
            stack.push_async_callback(app.stop)
        await start_client(bot)
        stack.push_async_callback(bot.stop)
        bot.mention = bot.me.mention
        bot.username = bot.me.username
        Config.BOT = bot
        tasks = []
        if os.getenv("RENDER_EXTERNAL_URL"):
            tasks.append(asyncio.create_task(track_usage()))
        try:
            for uid in Config.ADMIN:
                try:
                    await bot.send_message(uid, "**Bot Online ⚡**")
                except Exception:
                    logging.warning("Could not notify admin %s", uid)
            await idle()
        finally:
            Config.BOT = None
            tasks.extend(list(ACTIVE_TASKS.values()))
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
        handlers=[
            RotatingFileHandler("BotLog.txt", maxBytes=1024**2, backupCount=1),
            logging.StreamHandler(),
        ],
    )
    logging.getLogger("pyrogram").setLevel(logging.WARNING)
    # Pyrofork binds clients to the current event loop at construction time.
    # Drain remaining background tasks and async generators after clients stop.
    with asyncio.Runner(loop_factory=asyncio.get_event_loop) as runner:
        runner.run(main())
