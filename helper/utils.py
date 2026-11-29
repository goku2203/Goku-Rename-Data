# Core Utilities: Turbo Verify Pool, Log Channel, Photo-Aware safe_edit,
# Universal Auto-Delete, Force-Sub & Verify Cleanup, Shortener & 1-Tap Copy Cards

import asyncio
import base64
import html
import json
import logging
import re
import secrets
import time
from collections import OrderedDict
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

import aiohttp
from pyrogram import Client, enums
from pyrogram.errors import (
    ChannelInvalid,
    ChannelPrivate,
    ChatAdminRequired,
    FloodWait,
    MessageDeleteForbidden,
    MessageIdInvalid,
    MessageNotModified,
    PeerIdInvalid,
    UserNotParticipant,
)
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

try:
    from pyrogram.types import CopyTextButton
except ImportError:
    CopyTextButton = None

from config import Config
from helper.database import db

logger = logging.getLogger("FileStoreBot.Utils")


class RuntimeState:
    bot_username: str = ""
    bot_start_time: float = time.time()
    http_session: Optional[aiohttp.ClientSession] = None


runtime = RuntimeState()

SHORTLINK_CACHE: OrderedDict[str, str] = OrderedDict()
MAX_SHORTLINK_CACHE = 1000
INVITE_LINK_CACHE: Dict[Tuple[int, bool], Tuple[str, float]] = {}
KNOWN_USERS_SET = set()
USER_STATES: Dict[int, Dict[str, Any]] = {}
USER_LOCKS: Dict[int, asyncio.Lock] = {}
FSUB_PROMPT_MSGS: Dict[int, List[Tuple[int, int]]] = {}
VERIFY_PROMPT_MSGS: Dict[int, List[Tuple[int, int]]] = {}
VERIFY_SUCCESS_MSGS: Dict[int, List[Tuple[int, int]]] = {}

VERIFY_POOL: List[Tuple[str, str]] = []
VERIFY_POOL_SIZE = 6
VERIFY_POOL_LOCK = asyncio.Lock()
ACTIVE_VERIFY_TOKENS: Dict[str, Dict[str, Any]] = {}


def get_user_lock(user_id: int) -> asyncio.Lock:
    if user_id not in USER_LOCKS:
        USER_LOCKS[user_id] = asyncio.Lock()
    return USER_LOCKS[user_id]


def is_admin(user_id: int) -> bool:
    return user_id == Config.OWNER_ID or user_id in db.get_settings().get("admins", [])


def can_upload(user_id: int) -> bool:
    return is_admin(user_id) or bool(db.get_settings().get("public_mode", False))


def user_replies_allowed(user_id: int) -> bool:
    return is_admin(user_id) or bool(db.get_settings().get("user_reply_enabled", False))


def get_log_channel_id() -> int:
    val = db.get_settings().get("log_channel_id", Config.LOG_CHANNEL_ID)
    try:
        return int(val or 0)
    except Exception:
        return 0


async def send_log(client: Client, text: str) -> None:
    log_cid = get_log_channel_id()
    if not log_cid:
        return
    try:
        await client.send_message(
            chat_id=log_cid,
            text=text,
            parse_mode=enums.ParseMode.HTML,
            disable_web_page_preview=True,
        )
    except Exception as exc:
        logger.warning("Failed sending log to %s: %s", log_cid, exc)


def normalize_fsub_channels(raw_list: List[Any]) -> List[Dict[str, Any]]:
    normalized = []
    seen = set()
    for item in raw_list or []:
        if isinstance(item, dict) and "id" in item:
            cid = int(item["id"])
            req = bool(item.get("req", False))
        else:
            cid = int(item)
            req = False
        if cid not in seen:
            seen.add(cid)
            normalized.append({"id": cid, "req": req})
    return normalized


def encode_b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii").rstrip("=")


def decode_b64(encoded: str) -> str:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode(encoded + padding).decode("utf-8")


def format_bytes(size: Optional[int]) -> str:
    if not size:
        return "Unknown"
    power = 1024
    n = 0
    labels = {0: "B", 1: "KB", 2: "MB", 3: "GB", 4: "TB"}
    value = float(size)
    while value >= power and n < 4:
        value /= power
        n += 1
    return f"{value:.2f} {labels[n]}"


def format_duration(seconds: int) -> str:
    seconds = max(0, int(seconds))
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if secs or not parts:
        parts.append(f"{secs}s")
    return " ".join(parts)


def parse_duration(raw: str) -> Optional[int]:
    s = raw.strip().lower()
    if s in ("lifetime", "permanent", "perm", "forever"):
        return 86400 * 365 * 50
    m = re.fullmatch(r"(\d+)(s|m|min|h|hr|d|w|mo|y)", s)
    if not m:
        return None
    val = int(m.group(1))
    unit = m.group(2)
    mult = {
        "s": 1,
        "m": 60,
        "min": 60,
        "h": 3600,
        "hr": 3600,
        "d": 86400,
        "w": 86400 * 7,
        "mo": 86400 * 30,
        "y": 86400 * 365,
    }[unit]
    return val * mult


def get_media_info(msg: Message) -> Tuple[str, str]:
    media = (
        msg.document
        or msg.video
        or msg.audio
        or msg.animation
        or msg.voice
        or msg.video_note
    )
    if media:
        fname = getattr(media, "file_name", None) or f"Media_{msg.id}"
        fsize = format_bytes(getattr(media, "file_size", 0))
        return html.escape(fname), fsize
    if msg.photo:
        return f"Photo_{msg.id}.jpg", format_bytes(msg.photo.file_size)
    return f"Message_{msg.id}", "N/A"


def build_caption(msg: Message, settings: Dict[str, Any]) -> Optional[str]:
    original = msg.caption.html if msg.caption else ""
    if not settings.get("use_custom_caption"):
        return original or None
    tpl = settings.get("custom_caption", "")
    if not tpl:
        return original or None
    filename, filesize = get_media_info(msg)
    try:
        return tpl.format(filename=filename, filesize=filesize, caption=original)
    except Exception:
        return original or None


async def safe_edit(
    cb: CallbackQuery,
    text: str,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
    disable_web_page_preview: bool = True,
) -> None:
    try:
        if cb.message and cb.message.media:
            await cb.message.edit_caption(
                caption=text,
                reply_markup=reply_markup,
                parse_mode=enums.ParseMode.HTML,
            )
        else:
            await cb.message.edit_text(
                text=text,
                reply_markup=reply_markup,
                parse_mode=enums.ParseMode.HTML,
                disable_web_page_preview=disable_web_page_preview,
            )
    except MessageNotModified:
        pass
    except Exception as exc:
        logger.debug("safe_edit error: %s", exc)


async def safe_edit_message(
    client: Client,
    chat_id: int,
    msg_id: int,
    is_media: bool,
    text: str,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
) -> bool:
    try:
        if is_media:
            await client.edit_message_caption(
                chat_id=chat_id,
                message_id=msg_id,
                caption=text,
                reply_markup=reply_markup,
                parse_mode=enums.ParseMode.HTML,
            )
        else:
            await client.edit_message_text(
                chat_id=chat_id,
                message_id=msg_id,
                text=text,
                reply_markup=reply_markup,
                parse_mode=enums.ParseMode.HTML,
                disable_web_page_preview=True,
            )
        return True
    except MessageNotModified:
        return True
    except Exception:
        return False


async def safe_delete_msg(msg: Optional[Message]) -> None:
    if not msg:
        return
    try:
        await msg.delete()
    except Exception:
        pass


async def delete_message_ids(client: Client, chat_id: int, msg_ids: List[int]) -> None:
    clean = [int(i) for i in msg_ids if i]
    if not clean:
        return
    for i in range(0, len(clean), 100):
        try:
            await client.delete_messages(chat_id, clean[i : i + 100])
        except Exception:
            pass


def schedule_delete_msgs(
    client: Client, chat_id: int, msg_ids: List[int], delay: int = 5
) -> None:
    async def _runner():
        await asyncio.sleep(max(1, int(delay)))
        await delete_message_ids(client, chat_id, msg_ids)

    asyncio.create_task(_runner())


async def reply_temp(
    client: Client,
    msg: Message,
    text: str,
    delay: int = 6,
    delete_user_msg: bool = False,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
) -> Message:
    sent = await msg.reply_text(
        text, reply_markup=reply_markup, disable_web_page_preview=True
    )
    if db.get_settings().get("temp_msg_auto_delete", True):
        ids = [sent.id]
        if delete_user_msg:
            ids.append(msg.id)
        schedule_delete_msgs(client, msg.chat.id, ids, delay)
    return sent


async def clear_tracked_prompts(
    client: Client, store: Dict[int, List[Tuple[int, int]]], user_id: int
) -> None:
    items = store.pop(user_id, [])
    if not items:
        return
    by_chat: Dict[int, List[int]] = {}
    for cid, mid in items:
        by_chat.setdefault(cid, []).append(mid)
    for cid, mids in by_chat.items():
        await delete_message_ids(client, cid, mids)


async def shorten_url(long_url: str, force: bool = False) -> Tuple[str, bool]:
    settings = db.get_settings()
    if not force and not settings.get("shortener_enabled"):
        return long_url, False

    domain = (
        settings.get("shortener_domain", "")
        .strip()
        .replace("https://", "")
        .replace("http://", "")
        .rstrip("/")
    )
    api_key = settings.get("shortener_api", "").strip()
    if not domain or not api_key:
        return long_url, False

    cache_key = f"{domain}:{long_url}"
    if cache_key in SHORTLINK_CACHE:
        SHORTLINK_CACHE.move_to_end(cache_key)
        return SHORTLINK_CACHE[cache_key], True

    endpoint = f"https://{domain}/api?api={quote(api_key)}&url={quote(long_url)}"
    try:
        assert runtime.http_session is not None
        async with runtime.http_session.get(
            endpoint, timeout=aiohttp.ClientTimeout(total=6)
        ) as resp:
            if resp.status == 200:
                body = await resp.text()
                try:
                    data = json.loads(body)
                    short = (
                        data.get("shortenedUrl")
                        or data.get("short_url")
                        or data.get("shortlink")
                        or data.get("url")
                    )
                except json.JSONDecodeError:
                    short = body.strip() if body.strip().startswith("http") else None

                if short and str(short).startswith("http"):
                    SHORTLINK_CACHE[cache_key] = short
                    if len(SHORTLINK_CACHE) > MAX_SHORTLINK_CACHE:
                        SHORTLINK_CACHE.popitem(last=False)
                    return short, True
    except Exception as exc:
        logger.warning("Shortener error (%s): %s", domain, exc)

    return long_url, False


def clear_verify_pool() -> None:
    VERIFY_POOL.clear()


async def refill_verify_pool(target_size: int = VERIFY_POOL_SIZE) -> int:
    settings = db.get_settings()
    if (
        not runtime.bot_username
        or not runtime.http_session
        or not settings.get("shortener_enabled")
        or not settings.get("fast_verify_pool", True)
        or settings.get("shortener_mode") not in ("per_link", "verify")
    ):
        return len(VERIFY_POOL)

    if not settings.get("shortener_domain") or not settings.get("shortener_api"):
        return len(VERIFY_POOL)

    if VERIFY_POOL_LOCK.locked():
        return len(VERIFY_POOL)

    async with VERIFY_POOL_LOCK:
        needed = target_size - len(VERIFY_POOL)
        if needed <= 0:
            return len(VERIFY_POOL)

        async def _make_one() -> Optional[Tuple[str, str]]:
            tok = secrets.token_urlsafe(10).replace("-", "").replace("_", "")[:12]
            raw = f"https://t.me/{runtime.bot_username}?start=verify_{tok}"
            short, ok = await shorten_url(raw, force=True)
            return (tok, short) if ok else None

        results = await asyncio.gather(
            *[_make_one() for _ in range(needed)], return_exceptions=True
        )
        for item in results:
            if isinstance(item, tuple):
                VERIFY_POOL.append(item)

        if len(ACTIVE_VERIFY_TOKENS) > 2000:
            cutoff = time.time() - 3600
            stale = [k for k, v in ACTIVE_VERIFY_TOKENS.items() if v.get("ts", 0) < cutoff]
            for k in stale:
                ACTIVE_VERIFY_TOKENS.pop(k, None)

        return len(VERIFY_POOL)


async def pop_fast_verify_link() -> Tuple[str, str]:
    settings = db.get_settings()
    if settings.get("fast_verify_pool", True) and VERIFY_POOL:
        tok, short_url = VERIFY_POOL.pop(0)
        asyncio.create_task(refill_verify_pool())
        return tok, short_url

    tok = secrets.token_urlsafe(10).replace("-", "").replace("_", "")[:12]
    raw = f"https://t.me/{runtime.bot_username}?start=verify_{tok}"
    short_url, _ = await shorten_url(raw, force=True)
    if settings.get("fast_verify_pool", True):
        asyncio.create_task(refill_verify_pool())
    return tok, short_url


async def generate_bot_link(
    payload: str, allow_direct_shorten: bool = True
) -> Tuple[str, str, bool]:
    raw_link = f"https://t.me/{runtime.bot_username}?start={payload}"
    settings = db.get_settings()
    if (
        allow_direct_shorten
        and settings.get("shortener_enabled")
        and settings.get("shortener_mode") == "direct"
    ):
        short_url, ok = await shorten_url(raw_link)
        return short_url, raw_link, ok
    return raw_link, raw_link, False


async def store_message_in_db_channel(client: Client, msg: Message) -> int:
    while True:
        try:
            copied = await msg.copy(chat_id=Config.DB_CHANNEL_ID)
            return copied.id
        except FloodWait as fw:
            await asyncio.sleep(fw.value + 1)


async def create_single_link(
    client: Client, msg: Message, creator_id: int
) -> Tuple[str, str, str, bool]:
    db_msg_id = await store_message_in_db_channel(client, msg)
    payload = f"get_{encode_b64(str(db_msg_id))}"
    await db.save_link(payload, "single", [db_msg_id], creator_id)
    primary, raw, shortened = await generate_bot_link(payload)
    return payload, primary, raw, shortened


async def create_batch_link(
    msg_ids: List[int],
    creator_id: int,
    is_range: bool = False,
    link_type: Optional[str] = None,
) -> Tuple[str, str, str, bool]:
    code = f"bat_{secrets.token_urlsafe(7).replace('-', '').replace('_', '')[:10]}"
    ltype = link_type or ("batch_range" if is_range else "batch_list")
    await db.save_link(code, ltype, msg_ids, creator_id)
    primary, raw, shortened = await generate_bot_link(code)
    return code, primary, raw, shortened


async def send_link_card(
    msg: Message,
    primary_url: str,
    raw_url: str,
    shortened: bool,
    label: str = "Single File",
    count: int = 1,
) -> None:
    count_txt = f" ({count} files)" if count > 1 else ""
    lines = [
        f"✅ <b>{label} Link Ready{count_txt}!</b>",
        "━━━━━━━━━━━━━━━━━━━━",
    ]
    if shortened:
        lines.append(f"🔗 <b>Shortened Link (Tap to Copy):</b>\n<code>{primary_url}</code>")
        lines.append(f"📎 <b>Direct Link (Tap to Copy):</b>\n<code>{raw_url}</code>")
    else:
        lines.append(f"🔗 <b>Shareable Link (Tap to Copy):</b>\n<code>{primary_url}</code>")

    buttons = []
    if CopyTextButton is not None:
        if shortened:
            buttons.append(
                [
                    InlineKeyboardButton(
                        "📋 Copy Short Link", copy_text=CopyTextButton(text=primary_url)
                    ),
                    InlineKeyboardButton(
                        "📋 Copy Direct Link", copy_text=CopyTextButton(text=raw_url)
                    ),
                ]
            )
        else:
            buttons.append(
                [
                    InlineKeyboardButton(
                        "📋 Copy Link", copy_text=CopyTextButton(text=primary_url)
                    )
                ]
            )

    buttons.append(
        [
            InlineKeyboardButton("🚀 Open Link", url=primary_url),
            InlineKeyboardButton(
                "📤 Share", url=f"https://t.me/share/url?url={quote(primary_url)}"
            ),
        ]
    )
    await msg.reply_text(
        "\n\n".join(lines),
        reply_markup=InlineKeyboardMarkup(buttons),
        disable_web_page_preview=True,
    )


async def check_force_sub(
    client: Client, user_id: int
) -> List[Tuple[str, str, bool]]:
    if is_admin(user_id):
        return []

    channels = normalize_fsub_channels(
        db.get_settings().get("force_sub_channels", [])
    )
    if not channels:
        return []

    async def _check_one(ch: Dict[str, Any]) -> Optional[Tuple[str, str, bool]]:
        chat_id = int(ch["id"])
        is_req = bool(ch.get("req", False))
        try:
            member = await client.get_chat_member(chat_id, user_id)
            if member.status in (
                enums.ChatMemberStatus.MEMBER,
                enums.ChatMemberStatus.ADMINISTRATOR,
                enums.ChatMemberStatus.OWNER,
            ):
                return None
        except UserNotParticipant:
            if is_req and await db.has_join_request(chat_id, user_id):
                return None
        except (ChatAdminRequired, ChannelPrivate, PeerIdInvalid, ChannelInvalid) as exc:
            logger.warning("FSub skipped for %s: %s", chat_id, exc)
            return None
        except Exception as exc:
            logger.warning("FSub error for %s: %s", chat_id, exc)
            return None

        now = time.time()
        cache_key = (chat_id, is_req)
        cached = INVITE_LINK_CACHE.get(cache_key)
        try:
            chat = await client.get_chat(chat_id)
            title = chat.title or "Required Channel"
            if cached and (now - cached[1]) < 300:
                return title, cached[0], is_req

            if is_req:
                inv = await client.create_chat_invite_link(
                    chat_id, creates_join_request=True
                )
                url = inv.invite_link
            elif chat.username:
                url = f"https://t.me/{chat.username}"
            elif chat.invite_link:
                url = chat.invite_link
            else:
                url = await client.export_chat_invite_link(chat_id)

            INVITE_LINK_CACHE[cache_key] = (url, now)
            return title, url, is_req
        except Exception as exc:
            logger.warning("Could not create invite for %s: %s", chat_id, exc)
            return None

    results = await asyncio.gather(*[_check_one(c) for c in channels])
    return [r for r in results if r is not None]


async def schedule_auto_delete(
    client: Client,
    chat_id: int,
    sent_msg_ids: List[int],
    notice_msg_id: Optional[int],
    delay: int,
    after_msg: str,
    retry_payload: str,
    show_after_msg: bool = False,
) -> None:
    try:
        await asyncio.sleep(delay)
        to_delete = list(sent_msg_ids)
        if not show_after_msg and notice_msg_id:
            to_delete.append(notice_msg_id)

        for i in range(0, len(to_delete), 100):
            chunk = to_delete[i : i + 100]
            try:
                await client.delete_messages(chat_id, chunk)
            except (MessageDeleteForbidden, MessageIdInvalid):
                pass
            except FloodWait as fw:
                await asyncio.sleep(fw.value + 1)
                await client.delete_messages(chat_id, chunk)

        if not show_after_msg:
            return

        retry_markup = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "♻️ Get Files Again",
                        url=f"https://t.me/{runtime.bot_username}?start={retry_payload}",
                    )
                ]
            ]
        )

        if notice_msg_id:
            try:
                await client.edit_message_text(
                    chat_id=chat_id,
                    message_id=notice_msg_id,
                    text=after_msg,
                    reply_markup=retry_markup,
                    parse_mode=enums.ParseMode.HTML,
                    disable_web_page_preview=True,
                )
                return
            except Exception:
                pass

        await client.send_message(
            chat_id=chat_id,
            text=after_msg,
            reply_markup=retry_markup,
            parse_mode=enums.ParseMode.HTML,
            disable_web_page_preview=True,
        )
    except Exception as exc:
        logger.debug("Auto-delete task error: %s", exc)
