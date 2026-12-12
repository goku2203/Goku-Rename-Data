# (c) @Goku_Stark
# Don't Remove Credit 😔
# Telegram Channel @Goku_Stark
# Developer @Goku_Stark
# Special Thanks To @Goku_Stark
# Update Channel @goku_stark
"""
Apache License 2.0
Copyright (c) 2025 @goku_stark

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:
The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.
THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

Telegram Link : https://t.me/goku_stark
Repo Link : https://t.me/Goku_Stark
License Link : https://t.me/Goku_Stark
"""

from aiohttp import web
import asyncio
import time
import psutil
from pathlib import Path
from config import Config
from plugins import __version__
from helper.utils import humanbytes
from helper.database import goku_stark
from plugins.start_and_cb import get_render_memory

TEMPLATE = (Path(__file__).resolve().parents[1] / "templates/welcome.html").read_text(
    encoding="utf-8"
)
_count_lock = asyncio.Lock()
_last_count = 0
_expires = 0


async def cached_count():
    global _last_count, _expires
    async with _count_lock:
        if time.monotonic() >= _expires:
            try:
                _last_count = await asyncio.wait_for(goku_stark.total_users_count(), 3)
            except Exception:
                _expires = time.monotonic() + 5
                _last_count = "Unavailable"
                return _last_count
            _expires = time.monotonic() + 30
        return _last_count


def ready():
    return (
        Config.BOT is not None and Config.BOT.is_initialized and Config.BOT.is_connected
    )


DigitalAutoRenameBot = web.RouteTableDef()


@DigitalAutoRenameBot.get("/", allow_head=True)
async def root_route_handler(request):
    uptime = int(time.time() - Config.BOT_UPTIME)
    hours, rem = divmod(uptime, 3600)
    minutes, seconds = divmod(rem, 60)
    net = psutil.net_io_counters()
    fields = {
        "bot_status": "Operational" if ready() else "Starting",
        "bot_version": __version__,
        "total_users": await cached_count(),
        "premium_users": "Enabled" if Config.STRING_SESSION else "Disabled",
        "bot_uptime": f"{hours:02d}h{minutes:02d}m{seconds:02d}s",
        "cpu_usage": psutil.cpu_percent(),
        "ram_usage": get_render_memory()[2],
        "disk_usage": psutil.disk_usage(".").percent,
        "system_sent": humanbytes(net.bytes_sent) or "0 B",
        "system_recv": humanbytes(net.bytes_recv) or "0 B",
    }
    html = TEMPLATE
    for name, value in fields.items():
        html = html.replace("{{" + name + "}}", str(value))
    return web.Response(text=html, content_type="text/html")


@DigitalAutoRenameBot.get("/health", allow_head=True)
async def health_route_handler(request):
    if not ready():
        return web.Response(text="Starting", status=503)
    return web.Response(text="OK")


async def web_server():
    web_app = web.Application(client_max_size=30000000)
    web_app.add_routes(DigitalAutoRenameBot)
    return web_app
