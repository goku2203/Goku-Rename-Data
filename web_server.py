import logging
from aiohttp import web

from config import Config
from plugins.web_support import web_server


async def start_web_server():
    runner = web.AppRunner(await web_server())
    await runner.setup()
    try:
        await web.TCPSite(runner, "0.0.0.0", Config.PORT).start()
    except BaseException:
        await runner.cleanup()
        raise
    logging.info("Listening on port %s", Config.PORT)
    return runner
