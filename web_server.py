# Lightweight Keep-Alive Web Server (Render / Koyeb / Railway / Heroku)

import logging
import time
from aiohttp import web

from config import Config
from helper.utils import runtime

logger = logging.getLogger("FileStoreBot.Web")


async def start_web_server() -> web.AppRunner:
    async def health(_request: web.Request) -> web.Response:
        return web.json_response(
            {
                "status": "running",
                "version": "2.3-pro",
                "bot": f"@{runtime.bot_username}" if runtime.bot_username else "starting",
                "uptime_sec": int(time.time() - runtime.bot_start_time),
            }
        )

    web_app = web.Application()
    web_app.router.add_get("/", health)
    web_app.router.add_get("/health", health)
    runner = web.AppRunner(web_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", Config.PORT)
    await site.start()
    logger.info("Web Server listening on 0.0.0.0:%s", Config.PORT)
    return runner
