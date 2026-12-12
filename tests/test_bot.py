"""Offline checks. Telegram, TMDB and MongoDB calls are replaced with local fakes."""

import asyncio
import datetime
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
from types import SimpleNamespace as Obj
import unittest
from unittest.mock import AsyncMock, patch

os.environ.update(
    API_ID="123",
    API_HASH="test",
    BOT_TOKEN="123:test",
    ADMIN="1",
    DB_URL="mongodb://localhost",
    STRING_SESSION="",
    FORCE_SUB="",
    LOG_CHANNEL="",
    POST_CHANNEL_ID="0",
    PORT="10000",
)

from aiohttp.test_utils import TestClient, TestServer
from PIL import Image
from pyrogram import StopPropagation

import bot
from config import Config
from helper import media, utils
from plugins import (
    file_rename,
    force_sub,
    post_forward,
    poster,
    url_uploader,
    web_support,
)
from plugins.settings_backup import parse_settings, EXPORT_TYPE


def message(mid=1):
    return Obj(
        id=mid,
        chat=Obj(id=5),
        from_user=Obj(id=5),
        delete=AsyncMock(),
        edit=AsyncMock(),
        reply_text=AsyncMock(),
        _client=Obj(send_message=AsyncMock()),
    )


class BotTests(unittest.IsolatedAsyncioTestCase):
    async def test_plugins(self):
        Config.validate()
        client = bot.create_bot()
        client.load_plugins()
        await asyncio.sleep(0)
        callbacks = [
            getattr(h, "original_callback", h.callback).__name__
            for group in client.dispatcher.groups.values()
            for h in group
        ]
        for name in (
            "guard_message",
            "guard_callback",
            "start",
            "rename_start",
            "poster_cmd",
            "url_uploader_handler",
            "cancel_task_cb",
            "import_file_handler",
            "get_stats",
        ):
            self.assertEqual(callbacks.count(name), 1, name)
        self.assertIsNone(file_rename.app)
        self.assertEqual(min(client.dispatcher.groups), -10)

    async def test_config(self):
        with patch.object(Config, "BOT_TOKEN", ""):
            with self.assertRaisesRegex(ValueError, "BOT_TOKEN"):
                Config.validate()
        with patch.object(Config, "STRING_SESSION", "test"):
            with self.assertRaisesRegex(ValueError, "LOG_CHANNEL"):
                Config.validate()

    async def test_web_readiness_and_cache(self):
        app = await web_support.web_server()
        with (
            patch.object(web_support, "_expires", 0),
            patch.object(
                bot.goku_stark, "total_users_count", AsyncMock(return_value=42)
            ) as count,
        ):
            async with TestClient(TestServer(app)) as client:
                self.assertEqual((await client.get("/health")).status, 503)
                with patch.object(
                    Config, "BOT", Obj(is_initialized=True, is_connected=True)
                ):
                    self.assertEqual((await client.get("/health")).status, 200)
                    count.assert_not_called()
                    for _ in range(3):
                        html = await (await client.get("/")).text()
                        self.assertIn("Operational", html)
                        self.assertIn("42", html)
                        self.assertNotIn("{{", html)
                    count.assert_awaited_once()

    async def test_ban_precedes_import(self):
        banned = {
            "ban_status": {
                "is_banned": True,
                "ban_duration": 1,
                "banned_on": datetime.date.today().isoformat(),
            }
        }
        msg = message()
        with patch.object(bot.goku_stark, "add_user", AsyncMock(return_value=banned)):
            with self.assertRaises(StopPropagation):
                await force_sub.guard_message(None, msg)
        msg.reply_text.assert_awaited_once()

    async def test_settings_isolation(self):
        data = {
            "type": EXPORT_TYPE,
            "settings": {
                "dump_id": -100123,
                "dump_status": True,
                "ban_status": {},
                "prefix": "OK",
                "upload_type": "other",
            },
        }
        self.assertEqual(parse_settings(data, False)[0], {"prefix": "OK"})

    async def test_progress_throttled(self):
        msg = message()
        start = time.time()
        for current in range(1, 101):
            await utils.progress_for_pyrogram(current, 100, "upload", msg, start)
        self.assertEqual(msg.edit.await_count, 2)
        self.assertIn("100%", msg.edit.await_args.kwargs["text"])

    async def test_queue_order_and_cancel(self):
        output = []

        async def work(mid):
            msg = message(mid)
            msg._client.send_message.return_value = message(mid + 100)
            async with utils.QueueSlot(msg, "File", order=(mid, 0)):
                output.append(mid)

        with patch.object(utils, "_kick_refresh"):
            async with utils.QueueSlot(message(), "File"):
                tasks = [asyncio.create_task(work(i)) for i in (4, 2, 3)]
                await asyncio.sleep(0)
                tasks[-1].cancel()
                await asyncio.gather(tasks[-1], return_exceptions=True)
            await asyncio.wait_for(asyncio.gather(*tasks[:2]), 2)
        self.assertEqual(output, [2, 4])
        self.assertFalse(utils.QUEUE_WAITING)
        self.assertFalse(utils.file_queue_lock.locked())

    async def test_incomplete_download_preserves_source(self):
        msg = message()
        source = message(2)
        source.document = Obj(file_name=None, mime_type=None, file_size=10)
        source.caption = None
        source.media = Obj(value="document")
        msg.reply_to_message = source
        client = Obj(download_media=AsyncMock(return_value=None))
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(bot.goku_stark, "get_user_data", AsyncMock(return_value={})),
        ):
            ok = await file_rename._upload_doc_inner(
                client, Obj(message=msg), folder, {}
            )
        self.assertFalse(ok)
        source.delete.assert_not_awaited()

    async def test_file_success(self):
        msg = message()
        source = message(2)
        source.document = Obj(
            file_name="Test.pdf", mime_type=None, file_size=5, thumbs=None
        )
        source.caption = None
        source.media = Obj(value="document")
        msg.reply_to_message = source

        async def download(**kwargs):
            path = Path(kwargs["file_name"])
            path.write_bytes(b"12345")
            return str(path)

        client = Obj(
            download_media=download, send_document=AsyncMock(return_value=message(3))
        )
        with (
            patch.object(
                bot.goku_stark,
                "get_user_data",
                AsyncMock(return_value={"autopost": False}),
            ),
            patch.object(file_rename, "auto_delete"),
        ):
            ok = await file_rename.upload_doc(
                client, Obj(message=msg, data="upload#document")
            )
        self.assertTrue(ok)
        source.delete.assert_awaited_once()
        self.assertFalse(
            Path(client.send_document.await_args.kwargs["document"]).exists()
        )
        self.assertFalse(utils.ACTIVE_TASKS)

    async def test_public_downloads_only(self):
        for addr in (
            "127.0.0.1",
            "10.0.0.1",
            "::1",
            "::ffff:192.168.0.1",
            "169.254.169.254",
        ):
            with self.assertRaises(OSError):
                url_uploader.public_socket(
                    (socket.AF_INET, socket.SOCK_STREAM, 0, "", (addr, 443))
                )

    async def test_stream_limit_without_content_length(self):
        async def chunks(size):
            yield b"1234"
            yield b"5678"

        response = Obj(
            status=200,
            headers={},
            content_disposition=None,
            url="https://example.org/demo.pdf",
            content_length=None,
            content=Obj(iter_chunked=chunks),
        )
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(url_uploader.aiohttp.ClientSession, "get") as get,
            patch.object(url_uploader, "download_limit", return_value=6),
        ):
            get.return_value.__aenter__.return_value = response
            result = await url_uploader._process_url(
                None,
                message(),
                message(),
                str(response.url),
                {"upload_type": "doc"},
                folder,
            )
            self.assertIn("limit", result)
            self.assertEqual(next(Path(folder).iterdir()).stat().st_size, 4)

    async def test_name(self):
        _, _, name = url_uploader.plan_names(
            "Show [S03-E01] 720p.mkv", {"prefix": "../Tag"}
        )
        self.assertIn("S03E01", name)
        self.assertNotIn("/", name)
        self.assertEqual(media.safe_name(".."), "File")
        name = media.safe_name("🐉" * 80 + ".mp4")
        self.assertEqual(len(name), 60)
        self.assertTrue(name.endswith(".mp4"))

    async def test_poster_cache(self):
        with (
            patch.object(
                poster, "get_json", AsyncMock(return_value={"title": "Test"})
            ) as api,
            patch.object(poster, "INFO_CACHE", {}),
        ):
            for _ in range(2):
                self.assertEqual((await poster.get_info("movie", 99))["title"], "Test")
            api.assert_awaited_once()

    async def test_bulk_index(self):
        posts = [Obj(caption=f"Title {i}", text="", id=i) for i in range(200)]
        with (
            patch.object(post_forward, "_idx", AsyncMock()) as db,
            patch.object(post_forward, "_caches", {4: {}}),
        ):
            await post_forward._store_many(posts, 4)
            db.bulk_write.assert_awaited_once()
            self.assertEqual(len(post_forward._caches[4]), 200)

    async def test_thumb(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "thumb.jpg")
            Image.new("RGB", (1000, 500)).save(path)
            media.resize_thumb(path)
            with Image.open(path) as thumb:
                self.assertEqual(thumb.size, (320, 160))

    async def test_failed_ffmpeg_keeps_input(self):
        async def run(*args, **kwargs):
            if args[0] == "ffprobe":
                return 0, b'{"format":{"format_name":"matroska","duration":"5"}}'
            Path(args[-1]).write_bytes(b"truncated")
            return 1, b""

        with tempfile.TemporaryDirectory() as folder, patch.object(media, "_run", run):
            path = Path(folder, "test.mkv")
            path.write_bytes(b"original")
            await media.prepare_media(path)
            self.assertEqual(path.read_bytes(), b"original")
            self.assertEqual(list(path.parent.iterdir()), [path])

    async def test_real_ffmpeg(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "Show & 'Episode'.mkv")
            await asyncio.to_thread(
                subprocess.run,
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=duration=1",
                    "-map",
                    "0",
                    "-map",
                    "0",
                    "-metadata:s:a:0",
                    "language=eng",
                    "-metadata:s:a:1",
                    "language=tam",
                    str(path),
                ],
                check=True,
            )
            self.assertEqual(await media.prepare_media(path, "tam"), 1)
            data = json.loads(
                await asyncio.to_thread(
                    subprocess.check_output,
                    [
                        "ffprobe",
                        "-v",
                        "error",
                        "-of",
                        "json",
                        "-show_format",
                        "-show_streams",
                        str(path),
                    ],
                )
            )
            self.assertEqual(data["format"]["tags"]["title"], path.name)
            self.assertEqual(
                [s["disposition"]["default"] for s in data["streams"]], [0, 1]
            )

    async def test_captions(self):
        self.assertEqual(
            media.format_caption("{filename} {duration}", "Demo", 20, 65),
            "Demo 0:01:05",
        )
        for template in (
            "{wrong}",
            "{filename:1025}",
            "{duration.__class__}",
            "x" * 1025,
        ):
            with self.assertRaises(ValueError):
                media.format_caption(template, "Demo", 20, 65)

    async def test_queue_cap(self):
        progress = message()
        with patch.object(utils, "ACTIVE_TASKS", {i: True for i in range(24)}):
            result = await utils.run_cancellable(progress, asyncio.sleep(5))
            self.assertEqual(result, (None, False))
            self.assertIn("Queue full", progress.edit.await_args.args[0])

    async def test_url_success(self):
        async def chunks(size):
            yield b"demo"

        response = Obj(
            status=200,
            headers={},
            content_disposition=None,
            url="https://example.org/Show.pdf",
            content_length=4,
            content=Obj(iter_chunked=chunks),
        )
        client = Obj(send_document=AsyncMock(return_value=message(2)))
        with patch.object(url_uploader.aiohttp.ClientSession, "get") as get:
            get.return_value.__aenter__.return_value = response
            state = {}
            await url_uploader._process_url_queued(
                client,
                message(3),
                message(4),
                str(response.url),
                {"upload_type": "doc", "autopost": False},
                state,
            )
            self.assertTrue(state["done"])
            self.assertFalse(
                Path(client.send_document.await_args.kwargs["document"]).exists()
            )

    async def test_start_and_shutdown(self):
        runner = Obj(cleanup=AsyncMock())
        db = Obj(_client=Obj(close=lambda: None), db=Obj(command=AsyncMock()))
        client = Obj(
            start=AsyncMock(),
            stop=AsyncMock(),
            send_message=AsyncMock(),
            me=Obj(mention="Test", username="bot"),
            is_connected=True,
            is_initialized=True,
        )

        async def check():
            self.assertTrue(web_support.ready())

        with (
            patch.object(bot, "start_web_server", AsyncMock(return_value=runner)),
            patch.object(bot, "goku_stark", db),
            patch.object(bot, "idle", check),
            patch.object(bot, "create_bot", return_value=client),
        ):
            await bot.main()
        db.db.command.assert_awaited_once_with("ping")
        client.start.assert_awaited_once()
        client.stop.assert_awaited_once()
        runner.cleanup.assert_awaited_once()
        self.assertFalse(web_support.ready())
