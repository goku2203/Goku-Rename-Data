"""
POST FORWARD FEATURE
====================
File / URL upload start aagum pothu:
  1. Filename-la prefix kum S01 (any season) kum naduvula irukkura TITLE edukkum
  2. Un POST CHANNEL-la antha title irukkura image+caption post-a thedum
  3. Antha post-a DUMP channel-ku copy pannum  (file-ku MUNNADI)
  4. Appuram thaan file upload aagi dump-ku pogum

Download-la cancel pannina inga varaikkum code varave varaathu -> forward pogaadhu.
Upload-la cancel / error aana forward pannina post-a dump-la irunthu delete pannidum.

POST CHANNEL SET PANNA (permanent, DB-la save aagum, bot-la irunthe maathikalam):
  /post_channel -1001234567890   -> set / change   (admin only)
  /post_channel                  -> ippo enna channel nu paarkka
  /del_post_channel              -> remove (keezha irukkura default-ku povum)
  Bot-a antha channel-la ADMIN-a add pannanum.
"""
import os, re, asyncio, unicodedata
from pymongo import UpdateOne
from pyrogram import Client, filters
from pyrogram.errors import FloodWait
from helper.database import goku_stark
from config import Config

# =====================================================================
#  SETTINGS  (top-la irukkum)
# =====================================================================
DEFAULT_POST_CHANNEL_ID = 0  # Optional backup id (command-la set pannina adhuve first priority). Example: -1001234567890
POST_FORWARD_ENABLED = True  # False pannina intha feature muzhusa off
LOOKUP_TIMEOUT = 30          # seconds - post thedura time limit (upload stuck aagama irukka)
SCAN_BATCH = 200             # oru thadava ethana message id check pannum
SCAN_MAX_BATCHES = 100       # safety limit (100 x 200 = 20,000 messages)
AUTO_DELETE_SECS = 10        # /post_channel success/failed message ethana second-la auto delete aagum

# ---- BOT CHAT-LA VARRA MESSAGES (inga maathina podhum, vera edhuvum maatha vendaam) ----
POSTER_SENT_TXT = "<b>✅ Dump poster sent</b>"        # poster dump-ku poiduchu
POSTER_MISSING_TXT = "<b>⚠️ Dump poster missing</b>"  # name illa / poster kedaikkala / error / timeout - ellaathukum ithe
NOTICE_DELETE_SECS = 10                         # ippo antha message ethana second-la auto delete aagum
# =====================================================================

DEFAULT_POST_CHANNEL_ID = int(os.environ.get("POST_CHANNEL_ID") or DEFAULT_POST_CHANNEL_ID)

_idx = goku_stark.db["post_index"]   # {_id: message_id, norm, first}
_meta = goku_stark.db["post_meta"]   # {_id: channel_id, last_scanned}
_pending = goku_stark.db["post_pending"]   # forward aagi, file innum upload mudiyatha posts
_active = set()                      # ippo intha process-la upload nadakkura posts (delete pannakoodathu)
_settings = goku_stark.db["bot_settings"]   # {_id: "post_channel", value: channel_id}
_caches = {}                         # {channel_id: {message_id: (norm_full, norm_first_line)}}
_chan = {"loaded": False, "id": 0}
_lock = asyncio.Lock()


# ---------------------------------------------------------------------
#  POST CHANNEL (permanent setting - DB-la irukkum)
# ---------------------------------------------------------------------
async def get_post_channel() -> int:
    if not _chan["loaded"]:
        d = await _settings.find_one({"_id": "post_channel"})
        _chan["id"] = int(d["value"]) if d and d.get("value") else DEFAULT_POST_CHANNEL_ID
        _chan["loaded"] = True
    return _chan["id"]


async def set_post_channel(value):
    if value:
        await _settings.update_one({"_id": "post_channel"}, {"$set": {"value": int(value)}}, upsert=True)
    else:
        await _settings.delete_one({"_id": "post_channel"})
    _chan["loaded"] = False


# ---------------------------------------------------------------------
#  Text helpers
# ---------------------------------------------------------------------
_APOSTROPHES = "'\u2019\u2018\u02bc\u0060\u00b4"


def _norm(text: str) -> str:
    """lower-case, fancy fonts -> normal, apostrophe remove (JoJo's == JoJos), symbols/emoji remove, single spaces."""
    text = unicodedata.normalize("NFKC", text or "").lower()
    for ch in _APOSTROPHES:
        text = text.replace(ch, "")
    text = re.sub(r"[^\w\s]|_", " ", text, flags=re.UNICODE)
    return " ".join(text.split())


def _compact(text: str) -> str:
    """spaces ellaam remove (old index-la 'jojo s' nu save aanathum 'jojos' nu match aagum)."""
    return (text or "").replace(" ", "")


def _first_line(text: str) -> str:
    for line in (text or "").splitlines():
        n = _norm(line)
        if n:
            return n
    return ""


def rank_posts(cache: dict, title: str) -> list:
    """
    Title match aagura posts-a best -> worst order-la return pannum (message ids).
    Partial name irundhaalum match aagum:
      4   exact first line          3   first line title-la start aagum
      2   first line-la title irukku   1   full caption-la title irukku
      spaces/apostrophe different (JoJo's vs JoJos)  -> compact match (0.9 - 3.9)
      title words ellaam post-la irukku (order mukkiyam illa)  -> 0.5
    Same score-la ore title-ku rendu post irundha, FIRST (pazhaya) post munnadi varum.
    """
    t = _norm(title)
    if not t:
        return []
    padded = f" {t} "
    ct = _compact(t)
    t_words = set(t.split())
    scored = []
    for mid, (full, first) in cache.items():
        cfirst, cfull = _compact(first), _compact(full)
        if first == t:
            score, gap = 4, 0
        elif first.startswith(t + " "):
            score, gap = 3, len(first) - len(t)
        elif padded in f" {first} ":
            score, gap = 2, len(first) - len(t)
        elif padded in f" {full} ":
            score, gap = 1, len(full) - len(t)
        elif ct and cfirst == ct:
            score, gap = 3.9, 0
        elif ct and cfirst.startswith(ct):
            score, gap = 2.9, len(cfirst) - len(ct)
        elif ct and ct in cfirst:
            score, gap = 1.9, len(cfirst) - len(ct)
        elif ct and ct in cfull:
            score, gap = 0.9, len(cfull) - len(ct)
        elif t_words and t_words <= set(first.split()):
            score, gap = 0.5, len(first) - len(t)
        elif len(first.split()) >= 3 and set(first.split()) <= t_words:
            score, gap = 0.4, len(t) - len(first)      # post name chinna, file title perusa
        else:
            continue
        scored.append((-score, gap, mid))
    scored.sort()
    return [mid for _, _, mid in scored]


# ---------------------------------------------------------------------
#  Index (Mongo-la save aagum -> Render restart aanaalum poidaathu)
# ---------------------------------------------------------------------
async def _load_cache(chan):
    if chan not in _caches:
        cache = {}
        async for d in _idx.find({"chan": chan}):
            cache[d["mid"]] = (d.get("norm", ""), d.get("first", ""))
        _caches[chan] = cache
    return _caches[chan]


def _post_data(msg, chan):
    text = msg.caption or msg.text or ""
    norm, first = _norm(text), _first_line(text)
    if not norm:
        return
    return {"chan": chan, "mid": msg.id, "norm": norm, "first": first}


async def _store_many(messages, chan):
    posts = [post for msg in messages if (post := _post_data(msg, chan))]
    if not posts:
        return
    writes = [
        UpdateOne({"_id": f"{chan}:{post['mid']}"}, {"$set": post}, upsert=True)
        for post in posts
    ]
    await _idx.bulk_write(writes, ordered=False)
    cache = await _load_cache(chan)
    for post in posts:
        cache[post["mid"]] = (post["norm"], post["first"])


async def _store(msg, chan):
    await _store_many([msg], chan)


async def _forget(chan, mid: int):
    await _idx.delete_one({"_id": f"{chan}:{mid}"})
    cache = await _load_cache(chan)
    cache.pop(mid, None)


async def _get_batch(bot, chan, ids):
    for _ in range(3):
        try:
            res = await bot.get_messages(chan, ids)
            return res if isinstance(res, list) else [res]
        except FloodWait as e:
            await asyncio.sleep(e.value + 1)
    return []


async def _catch_up(bot, chan):
    """
    Channel-la ippo varaikkum irukkura ellaa posts-um index pannum.
    First time = full scan. Appuram = last_scanned-la irunthu mattum (1 chinna call).
    Bot offline-la irukkum pothu pottta posts-um ithula pidikkum.
    """
    async with _lock:
        await _load_cache(chan)
        meta = await _meta.find_one({"_id": chan})
        first_run = meta is None
        last = (meta or {}).get("last_scanned", 0)
        cursor, empty_batches = last + 1, 0
        need_empty = 2 if first_run else 1

        for _ in range(SCAN_MAX_BATCHES):
            msgs = await _get_batch(bot, chan, list(range(cursor, cursor + SCAN_BATCH)))
            found = [m for m in msgs if m and not getattr(m, "empty", False)]
            if found:
                empty_batches = 0
                await _store_many(found, chan)
                last = max(last, max(m.id for m in found))
            else:
                empty_batches += 1
                if empty_batches >= need_empty:
                    break
            cursor += SCAN_BATCH

        await _meta.update_one({"_id": chan}, {"$set": {"last_scanned": last}}, upsert=True)


# ---------------------------------------------------------------------
#  Live indexing: post channel-la puthu post / edit pottaa udane index aagum
#  (channel maathinaalum auto-va puthu channel-a follow pannum)
# ---------------------------------------------------------------------
async def _is_post_chan(_, __, message):
    chan = await get_post_channel()
    return bool(chan) and message.chat.id == chan


_post_chan_filter = filters.create(_is_post_chan)


@Client.on_message(filters.channel & _post_chan_filter, group=5)
async def _on_new_post(client, message):
    try:
        await _store(message, message.chat.id)
    except Exception as e:
        print(f"[POST-INDEX] new post error: {e}", flush=True)


@Client.on_edited_message(filters.channel & _post_chan_filter, group=5)
async def _on_edited_post(client, message):
    try:
        await _store(message, message.chat.id)
    except Exception as e:
        print(f"[POST-INDEX] edit error: {e}", flush=True)


# ---------------------------------------------------------------------
#  Auto delete (MESSAGES mattum - un post channel posts-a ethum delete pannaadhu)
# ---------------------------------------------------------------------
def auto_delete(*msgs, delay=None):
    """Command + bot reply-a konjam neram kazhichu delete pannum (handler-a block pannaadhu)."""
    delay = AUTO_DELETE_SECS if delay is None else delay

    async def _job():
        await asyncio.sleep(delay)
        for m in msgs:
            if m:
                try:
                    await m.delete()
                except Exception:
                    pass
    asyncio.create_task(_job())


async def announce_post(bot, chat_id, title, handle, note=""):
    """
    Auto Post result-a bot chat-la ORE SHORT LINE-aa kaattum, AUTO_DELETE_SECS (10s) kazhichu auto delete.
      Success -> "✅ Dump poster sent"
      Fail    -> POSTER_MISSING_TXT (name illa / poster kedaikkala / channel / error / timeout - ellaathukum ithe)
    Auto Post OFF-na edhuvum anuppaadhu. Exception veliya vidaadhu -> upload break aagaadhu.
    """
    try:
        if handle:
            text = POSTER_SENT_TXT
        elif note:
            text = note
        else:
            return
        msg = await bot.send_message(chat_id, text)
        auto_delete(msg, delay=NOTICE_DELETE_SECS)
    except Exception as e:
        print(f"[POST-FORWARD] announce failed: {e}", flush=True)


# ---------------------------------------------------------------------
#  COMMANDS (admin only): /post_channel , /del_post_channel
# ---------------------------------------------------------------------
@Client.on_message(filters.private & filters.command("post_channel") & filters.user(Config.ADMIN))
async def post_channel_cmd(client, message):
    if len(message.command) == 1:
        cur = await get_post_channel()
        reply = await message.reply_text(
            f"📡 **Post Channel:** `{cur if cur else 'Not Set'}`\n\n"
            "Maathanum na:\n`/post_channel -1001234567890`\n\nRemove: `/del_post_channel`"
        )
        return auto_delete(message, reply)
    try:
        new_id = int(message.command[1])
    except ValueError:
        reply = await message.reply_text("❌ **Invalid ID!** Numbers mattum podu.\nExample: `/post_channel -1001234567890`")
        return auto_delete(message, reply)
    try:
        chat = await client.get_chat(new_id)
    except Exception as e:
        reply = await message.reply_text(
            f"❌ **Channel access illa:** `{e}`\n\nId correct-aa? Bot-a antha channel-la **admin**-aa add pannitiya?"
        )
        return auto_delete(message, reply)
    await set_post_channel(new_id)
    # puthu channel-a munnadiye index pannidalam (first upload fast-aa irukkum)
    async def _warm():
        try:
            await _catch_up(client, new_id)
        except Exception as e:
            print(f"[POST-INDEX] warm-up failed: {e}", flush=True)
    asyncio.create_task(_warm())
    reply = await message.reply_text(
        f"✅ **Post Channel Set!**\n\n📡 **{chat.title}**\n🆔 `{new_id}`\n\n"
        "Permanent-aa save aachu. Posts index aaga aarambichiduchu."
    )
    auto_delete(message, reply)


@Client.on_message(filters.private & filters.command("del_post_channel") & filters.user(Config.ADMIN))
async def del_post_channel_cmd(client, message):
    await set_post_channel(None)
    cur = await get_post_channel()
    reply = await message.reply_text(
        "🗑️ **Post Channel removed.**" + (f"\nDefault channel `{cur}` use aagum." if cur else "\nAuto Post nikkum (channel illa).")
    )
    auto_delete(message, reply)


# ---------------------------------------------------------------------
#  PUBLIC API  (file_rename.py & url_uploader.py use pannum)
# ---------------------------------------------------------------------
async def _copy(bot, chan, target_chat, mid):
    for _ in range(2):
        try:
            return await bot.copy_message(chat_id=target_chat, from_chat_id=chan, message_id=mid)
        except FloodWait as e:
            await asyncio.sleep(e.value + 1)
    return None


async def _cleanup_orphans(bot, target_chat, title):
    """
    Munnadi forward aagi, aana upload cancel/fail/crash-la file pogaama nindra post-a
    (delete fail aanaalum) ippo delete pannidum. Appo same name-ku rende post irukkaadhu.
    Ippo vera upload-la nadakkura (active) posts-a thodaadhu.
    """
    t = _norm(title)
    async for d in _pending.find({"chat": target_chat, "tnorm": t}):
        if d["_id"] in _active:
            continue
        try:
            await bot.delete_messages(target_chat, d["mid"])
        except Exception as e:
            print(f"[POST-FORWARD] orphan delete failed: {e}", flush=True)
            continue
        await _pending.delete_one({"_id": d["_id"]})


async def _mark_pending(sent, title):
    key = f"{sent.chat.id}:{sent.id}"
    _active.add(key)
    await _pending.update_one(
        {"_id": key}, {"$set": {"chat": sent.chat.id, "mid": sent.id, "tnorm": _norm(title)}}, upsert=True
    )


async def _send(bot, chan, title, target_chat):
    await _catch_up(bot, chan)
    cache = await _load_cache(chan)
    await _cleanup_orphans(bot, target_chat, title)
    for mid in rank_posts(cache, title)[:3]:
        try:
            sent = await _copy(bot, chan, target_chat, mid)
        except Exception as e:
            # post delete aagirukkum -> index-la irunthu remove pannitu next best-a try pannum
            print(f"[POST-FORWARD] copy failed for {mid}: {e}", flush=True)
            await _forget(chan, mid)
            continue
        if sent:
            await _mark_pending(sent, title)
            return sent, ""
    return None, POSTER_MISSING_TXT


class PostHandle:
    """Forward aana post-oda reference. shared_key irundha 'Once per series' mode (rendu episodes ore post-a share pannum)."""
    def __init__(self, chat_id, mid, shared_key=None):
        self.chat_id, self.mid, self.shared_key = chat_id, mid, shared_key

    @property
    def key(self):
        return f"{self.chat_id}:{self.mid}"


_series = goku_stark.db["post_series"]   # {_id: "chat:title", mid} - intha series-ku post already dump-la irukku
_shared = {}                             # (chat, title) -> {"mid", "refs", "ok"}  (ippo upload nadakkura shared posts)
_key_locks = {}


def _key_lock(key):
    if key not in _key_locks:
        _key_locks[key] = asyncio.Lock()
    return _key_locks[key]


async def _post_exists(bot, chat_id, mid) -> bool:
    try:
        res = await bot.get_messages(chat_id, mid)
        res = res[0] if isinstance(res, list) else res
        return bool(res) and not getattr(res, "empty", False)
    except Exception:
        return False


async def _send_once(bot, chan, title, target_chat):
    """
    ONCE PER SERIES mode:
      * Ep1 upload nadakkum pothu Ep2 vanthaalum -> ore post-a share pannum (puthusa anuppaadhu)
      * Munnadiye post dump-la irukku (Ep1 upload mudinjiruchu) -> post skip, file mattum pogum
      * Dump-la post-a nee delete pannirundha -> thirumba anuppum
    """
    key = (target_chat, _norm(title))
    async with _key_lock(key):
        st = _shared.get(key)
        if st:                                           # Ep1 innum upload aagittu irukku
            st["refs"] += 1
            return PostHandle(target_chat, st["mid"], key), ""
        rec = await _series.find_one({"_id": f"{key[0]}:{key[1]}"})
        if rec and await _post_exists(bot, target_chat, rec["mid"]):
            return None, ""                              # post already irukku -> skip
        sent, note = await _send(bot, chan, title, target_chat)
        if not sent:
            return None, note
        _shared[key] = {"mid": sent.id, "refs": 1, "ok": False}
        return PostHandle(sent.chat.id, sent.id, key), ""


async def send_post_for_title(bot, title, target_chat, user_id=None, settings=None):
    """
    Return: (PostHandle | None, note_text)
    Ethu nadanthaalum exception veliya poogaadhu -> upload ethaiyum break aagaadhu.
    (User cancel pannina mattum CancelledError veliya pogum - adhu correct.)
    """
    if not POST_FORWARD_ENABLED:
        return None, ""
    if settings is None:
        settings = (await goku_stark.get_user_data(user_id) or {}) if user_id else {}
    if not settings.get("autopost", True):
        return None, ""          # Settings-la Auto Post OFF
    chan = await get_post_channel()
    if not chan:
        return None, POSTER_MISSING_TXT
    title = (title or "").strip()
    if not title:
        return None, POSTER_MISSING_TXT
    once = settings.get("post_mode") == "once"
    try:
        if once:
            return await asyncio.wait_for(_send_once(bot, chan, title, target_chat), LOOKUP_TIMEOUT)
        sent, note = await asyncio.wait_for(_send(bot, chan, title, target_chat), LOOKUP_TIMEOUT)
        return (PostHandle(sent.chat.id, sent.id) if sent else None), note
    except asyncio.TimeoutError:
        return None, POSTER_MISSING_TXT
    except Exception as e:
        print(f"[POST-FORWARD] error: {e}", flush=True)
        return None, POSTER_MISSING_TXT


async def _delete_post(bot, handle):
    try:
        await bot.delete_messages(handle.chat_id, handle.mid)
        await _pending.delete_one({"_id": handle.key})     # clean
    except Exception as e:
        # delete fail -> pending-la irukkum, adutha same-name upload-la orphan-aa delete aagum
        print(f"[POST-FORWARD] discard failed: {e}", flush=True)
    finally:
        _active.discard(handle.key)


async def discard_post(bot, handle):
    """Upload cancel / fail aana forward pannina post-a dump-la irunthu delete pannum."""
    if not handle:
        return
    if handle.shared_key:
        st = _shared.get(handle.shared_key)
        if st:
            st["refs"] -= 1
            if st["refs"] <= 0:
                _shared.pop(handle.shared_key, None)
                if not st["ok"]:            # yaarum success aagala -> post-a delete
                    await _delete_post(bot, handle)
            return                          # vera episode innum antha post-a nambi irukku -> delete pannaadhu
    await _delete_post(bot, handle)


async def finish_post(bot, state, ok):
    """
    Upload mudinjathum (success / fail / cancel) udane, QUEUE LOCK innum irukkumbodhe call pannanum.
    ok=True -> post permanent.  ok=False -> post dump-la irunthu delete.
    state['post']-a clear pannidum -> double confirm / discard aagaadhu.
    """
    handle = state.pop("post", None)
    if not handle:
        return
    if ok:
        await confirm_post(handle)
    else:
        await discard_post(bot, handle)


async def confirm_post(handle):
    """File success-aa upload aachu -> intha post permanent (orphan illa)."""
    if not handle:
        return
    _active.discard(handle.key)
    try:
        await _pending.delete_one({"_id": handle.key})
        if handle.shared_key:
            st = _shared.get(handle.shared_key)
            chat_id, tnorm = handle.shared_key
            await _series.update_one(
                {"_id": f"{chat_id}:{tnorm}"}, {"$set": {"chat": chat_id, "tnorm": tnorm, "mid": handle.mid}}, upsert=True
            )
            if st:
                st["ok"] = True
                st["refs"] -= 1
                if st["refs"] <= 0:
                    _shared.pop(handle.shared_key, None)
    except Exception as e:
        print(f"[POST-FORWARD] confirm failed: {e}", flush=True)
