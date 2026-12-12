import os, re, time, math, socket, ipaddress, aiohttp, asyncio
from urllib.parse import urlparse, unquote
from pyrogram import Client, filters
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from helper.database import goku_stark
from helper.utils import humanbytes, TimeFormatter, QueueSlot, run_cancellable, safe_delete
from helper.media import download_limit, format_caption, job_directory, prepare_media, safe_name, thumbnail
from plugins.file_rename import deliver_file, DUMP_STICKER_ID, renamer
from script import script
from plugins.post_forward import send_post_for_title, discard_post, confirm_post, announce_post, finish_post, auto_delete

# Filename total length limit (file renamer-la irukkura same 60 limit)
MAX_NAME_LEN = 60


# =====================================================================
#  ANIMATION TEXT (URL flow mattum) - Upload bar-a touch pannala
# =====================================================================
CANCEL_MARKUP = InlineKeyboardMarkup([[InlineKeyboardButton("✖️ 𝙲𝙰𝙽𝙲𝙴𝙻 ✖️", callback_data="cancel_task")]])
ANIM_EDIT_EVERY = 2.5   # seconds (Telegram flood-ku safe)


def dots(tick: int) -> str:
    """tick 0,1,2,3,4.. -> '', '.', '..', '...', '' ..."""
    return "." * (tick % 4)


class Animated:
    """
    `async with Animated(msg, lambda t: "text"):` ulla irukkura work mudiyara varaikkum
    message-a thaaney animate pannum (dots maaridhu). Work mudinjathum / cancel aanalum thaaney nikkum.
    """
    def __init__(self, msg, make_text, interval=ANIM_EDIT_EVERY, markup=None):
        self.msg, self.make_text, self.interval, self.markup = msg, make_text, interval, markup
        self._task = None

    async def _run(self):
        tick = 0
        try:
            while True:
                try:
                    await self.msg.edit(self.make_text(tick), reply_markup=self.markup)
                except Exception:
                    pass          # MessageNotModified / FloodWait - ignore, animation continue
                tick += 1
                await asyncio.sleep(self.interval)
        except asyncio.CancelledError:
            return

    async def __aenter__(self):
        self._task = asyncio.ensure_future(self._run())
        return self

    async def __aexit__(self, exc_type, exc, tb):
        self._task.cancel()
        await asyncio.gather(self._task, return_exceptions=True)
        return False


async def show_verified(msg, name=None, total_size=None):
    """URL check OK aanathum "URL Verified ✅" mattum kaattum (bar illa, vera details illa)."""
    try:
        await msg.edit("<b>🔗 URL Vᴇʀɪꜰɪᴇᴅ ✅</b>", reply_markup=CANCEL_MARKUP)
    except Exception:
        pass


async def download_progress(current, total, msg, start, file_name, tick):
    """
    DOWNLOAD-ku mattum: animated 'Downloading...' header + same bar/layout.
    (Upload progress_for_pyrogram-a maathala.)
    """
    header = f"**📥 Downloading{dots(tick)}**"
    diff = max(time.time() - start, 0.001)

    if not total:
        text = f"{header}\n\n**Downloaded:** {humanbytes(current)}\n{file_name or ''}"
    else:
        percentage = min(current * 100 / total, 100)
        speed = current / diff
        eta_ms = round((total - current) / speed) * 1000 if speed > 0 else 0
        filled = math.floor(percentage / 5)
        bar = "▣" * filled + "▢" * (20 - filled)
        body = bar + script.RKN_PROGRESS.format(
            round(percentage, 2), humanbytes(current), humanbytes(total),
            humanbytes(speed), TimeFormatter(milliseconds=eta_ms) or "0 s", file_name or ""
        )
        text = f"{header}\n\n{body}"
    try:
        await msg.edit(text, reply_markup=CANCEL_MARKUP)
    except Exception:
        pass


def normalize_season_episode(name: str) -> str:
    """[S03-E01] / S03-E01 / S03 E01  ->  S03E01  (auto_rename parser-ku purira maathiri)"""
    name = re.sub(r'[\[\(]\s*(S\d{1,2})\s*[-_. ]?\s*(E(?:P)?\d{1,4})\s*[\]\)]', r' \1\2 ', name, flags=re.IGNORECASE)
    name = re.sub(r'(?<![A-Za-z0-9])(S\d{1,2})[-_. ](E(?:P)?\d{1,4})(?![A-Za-z0-9])', r'\1\2', name, flags=re.IGNORECASE)
    return name


def build_clean_filename(info, prefix, suffix, ext_str, limit=MAX_NAME_LEN):
    """File renamer maathiri filename: prefix + title + SxxExx + quality + suffix (spaces-oda, underscore illama)."""
    title = (info.get('title') or '').replace("_", " ")
    se = f"{info.get('season') or ''}{info.get('episode') or ''}"
    quality = (info.get('quality') or '').replace("_", " ")

    parts_except_title = [p for p in (prefix, se, quality, suffix) if p]
    extra_len = sum(len(p) for p in parts_except_title) + len(parts_except_title)
    ext_len = len(ext_str) + 1 if ext_str else 0

    max_title_len = limit - extra_len - ext_len
    if max_title_len > 0 and len(title) > max_title_len:
        title = title[:max_title_len].strip()
    elif max_title_len <= 0:
        title = ""

    name = " ".join(p for p in (prefix, title, se, quality, suffix) if p)
    name = re.sub(r'[\\/:*?"<>|]', "", name)   # file-system-ku problem varra characters mattum remove
    name = " ".join(name.split())
    return f"{name}.{ext_str}" if ext_str else name

def public_socket(address):
    """Validate the actual connection address, including every redirect."""
    family, kind, proto, _, endpoint = address
    ip = ipaddress.ip_address(endpoint[0])
    ip = getattr(ip, "ipv4_mapped", None) or ip
    if not ip.is_global or ip.is_multicast or ip.is_reserved:
        raise OSError("Only public download addresses are allowed")
    return socket.socket(family, kind, proto)


def plan_names(original_filename, user_data):
    """Original filename-la irunthu (info, caption name, output filename) kandupidikkum.
    Download START-aaga munnadiye call aagum -> progress-la OUTPUT name theriyum."""
    parse_name = normalize_season_episode(original_filename)
    info = renamer.extract_all_info(parse_name)
    format_template = user_data.get('format_template', "{filename}")
    if format_template is None:
        format_template = "{filename}"
    prefix = user_data.get('prefix', None)
    suffix = user_data.get('suffix', None)

    ext_str = (info.get('extension') or original_filename.rsplit('.', 1)[-1]).lstrip('.').strip()
    if not ext_str:
        ext_str = "mkv"
    info['extension'] = ext_str

    full_caption_name = renamer.apply_format_template(info, format_template)
    if not full_caption_name.endswith(f".{ext_str}"):
        full_caption_name += f".{ext_str}"

    cap_base = full_caption_name.rsplit('.', 1)[0]
    if prefix:
        cap_base = f"{prefix} {cap_base}"
    if suffix:
        cap_base = f"{cap_base} {suffix}"

    final_caption_name = f"{cap_base}.{ext_str}".strip()
    new_filename = (renamer.build_filename(info, format_template, prefix, suffix, ext_str, limit=MAX_NAME_LEN)
                    or build_clean_filename(info, prefix, suffix, ext_str))
    return info, final_caption_name, safe_name(new_filename)


async def _process_url(client, message, msg, url, user_data, directory, state=None):
    """
    Full URL -> download -> rename -> metadata -> upload flow.
    Final-a user-ku kaattura status text return pannum.
    Cancel aana CancelledError veliya pogum (run_cancellable handle pannum).
    """
    upload_type = user_data.get('upload_type')
    if not upload_type:
        return "⚠️ Default Output Format is not set!\n\nFirst use `/set_type` command to select Document or Video."
    actual_upload_type = "document" if upload_type == "doc" else "video"

    await msg.edit("`🔗 Verifying URL...`")

    if state is None:
        state = {}
    original_filename = "Downloaded_video.mkv"
    local_path = ""
    info = final_caption_name = new_filename = None

    # ---------- 1 & 2. Download ----------
    try:
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
        connector = aiohttp.TCPConnector(socket_factory=public_socket)
        timeout = aiohttp.ClientTimeout(total=7200, connect=30, sock_read=120)
        async with aiohttp.ClientSession(headers=headers, timeout=timeout, connector=connector) as session:
            async with session.get(url, allow_redirects=True) as response:
                if response.status != 200:
                    return "❌ Failed to download from the provided URL. Ensure it is a direct link."

                ctype = (response.headers.get('Content-Type') or "").lower()
                if ctype.startswith("text/html"):
                    return "❌ This is a web page, not a direct file link."

                disposition = response.content_disposition
                extracted_name = disposition.filename if disposition else None
                if not extracted_name:
                    extracted_name = os.path.basename(urlparse(str(response.url)).path)
                extracted_name = os.path.basename(unquote(extracted_name))
                if extracted_name and "." in extracted_name:
                    original_filename = extracted_name

                # Output name-a download-ku MUNNADIYE kandupidichu progress-la kaattrom
                info, final_caption_name, new_filename = plan_names(original_filename, user_data)

                local_path = os.path.join(directory, new_filename)
                total_size = response.content_length or 0
                limit = download_limit(directory)
                if total_size > limit:
                    return "❌ File exceeds the upload limit or available disk space."

                # URL OK -> "URL Verified ✅" (bar illa)
                await show_verified(msg, new_filename, total_size)

                with open(local_path, 'wb') as f:
                    downloaded = 0
                    start_time = time.time()
                    last_update = 0          # 0 -> first chunk-laye "Downloading..." kaattum
                    tick = 0
                    async for chunk in response.content.iter_chunked(1024 * 1024):
                        downloaded += len(chunk)
                        if downloaded > limit:
                            return "❌ File exceeds the upload limit or available disk space."
                        f.write(chunk)

                        if time.time() - last_update > 3:
                            await download_progress(downloaded, total_size, msg, start_time, new_filename, tick)
                            tick += 1
                            last_update = time.time()
    except asyncio.TimeoutError:
        return "❌ Download timed out. Server response kodukkala."
    except (OSError, aiohttp.ClientError, ValueError):
        return "❌ Could not download. Check the public direct link and available space."

    if not os.path.exists(local_path) or os.path.getsize(local_path) == 0:
        return "❌ Downloaded file is empty. Link-a check pannunga."

    async with Animated(msg, lambda t: f"`🏷️ Adding Metadata{dots(t)}`", markup=CANCEL_MARKUP):
        duration = await prepare_media(local_path, user_data.get("audio_lang"))

    # ---------- 4. Thumbnail & Caption ----------
    try:
        caption = format_caption(user_data.get("caption"), final_caption_name,
                                 os.path.getsize(local_path), duration)
    except ValueError as exc:
        return f"Invalid caption. Update /set_caption. {exc}"

    ph_path = await thumbnail(client, user_data.get("file_id"), directory)
    await msg.edit("`📤 Starting Upload...`", reply_markup=CANCEL_MARKUP)

    user_id = message.from_user.id
    dump_id = user_data.get("dump_id")
    dump_status = user_data.get("dump_status")
    target_chat = int(dump_id) if (dump_id and dump_status) else message.chat.id

    # ---------- 4.5 POST FORWARD (upload start: file-ku MUNNADI post dump-ku) ----------
    posted, post_note = await send_post_for_title(client, info.get('title'), target_chat, user_id, user_data)
    state['post'] = posted
    await announce_post(client, message.chat.id, info.get('title'), posted, post_note)   # bot chat-la 10s notice

    # ---------- 5. Upload ----------
    filw, error = await deliver_file(
        client, target_chat, actual_upload_type, local_path,
        ph_path, caption, duration, msg
    )

    if error:
        return f"❌ Upload Error: {error}"

    state['done'] = True
    if dump_id and dump_status and filw:
        try:
            await client.send_sticker(chat_id=int(dump_id), sticker=DUMP_STICKER_ID)
        except Exception:
            pass

    done_txt = script.DUMP_SENT_TXT if (dump_id and dump_status) else script.UPLOAD_SUCCESS_TXT
    return done_txt


async def _process_url_queued(client, message, msg, url, user_data, state):
    """
    QUEUE: lock download -> poster -> upload -> confirm/discard MUZHUSA hold pannum.
    Vera job run aagitu irundha "Link Added to Queue 1/2/3.." nu kaattum,
    queue-la add aana udane user anuppina link message auto delete aagum.
    """
    async with QueueSlot(msg, "Link", CANCEL_MARKUP, on_queued=lambda: safe_delete(message),
                         order=state.get('order'), registered=state.get('registered')):
        state['started'] = True        # queue-la irunthu velila vandhaachu (cancel text maarum)
        ok = False
        try:
            with job_directory() as directory:
                status = await _process_url(client, message, msg, url, user_data, directory, state)
            ok = bool(state.get('done'))
            return status
        finally:
            # lock release aagura MUNNADIYE post confirm / delete
            await finish_post(client, state, ok or state.get("done"))


async def _handle_one_url(client, message, url, user_data, rkn_processing, order=None, registered=None):
    """Oru link-ku full flow (queue -> download -> upload). Ovvoru link-kum thaniya progress message."""
    status = None     # user-ku kaattura final message
    state = {"order": order, "registered": registered}   # forward pannina post track panna (cancel/fail-na delete)

    try:
        status, cancelled = await run_cancellable(
            rkn_processing,
            _process_url_queued(client, message, rkn_processing, url, user_data, state)
        )
        if cancelled:
            # queue-la wait pannum bothe cancel panninaa vera text
            status = "❌ **Process Cancelled.**" if state.get('started') else "❌ **URL Removed from Queue.**"
    except Exception:
        status = "❌ Could not finish processing. Check the file and caption settings."
    finally:
        if state.get('post'):
            if state.get('done'):
                await confirm_post(state['post'])
            else:
                await discard_post(client, state['post'])   # upload cancel/fail -> post-um dump-la irunthu delete
        await safe_delete(message)     # user anuppina URL message - ELLA case-layum delete
        if registered is not None:
            registered.set()           # edhavadhu thappa pona kooda adutha link-a wait panna vaikkaadhu

    if status:
        try:
            await rkn_processing.edit(status)
            auto_delete(rkn_processing, delay=5)
        except Exception:
            pass


@Client.on_message(filters.private & filters.regex(r"^https?://"))
async def url_uploader_handler(client, message):
    user_id = message.from_user.id
    text = (message.text or "").strip()

    # Oru message-la 2-3 link (line by line) anuppina ovvoru link-um thaniya queue-la serum
    urls = re.findall(r"https?://\S+", text)
    if not urls:
        return

    user_data = await goku_stark.get_user_data(user_id) or {}

    if len(urls) == 1:
        rkn_processing = await message.reply_text("`⏳ Please wait...`", reply_markup=CANCEL_MARKUP)
        await _handle_one_url(client, message, urls[0], user_data, rkn_processing, order=(message.id, 0))
        return

    # MULTI LINK: line order-padiye queue-la register aaganum -> ovvoru link register aagura varaikkum wait
    tasks = []
    for idx, url in enumerate(urls):
        rkn_processing = await message.reply_text("`⏳ Please wait...`", reply_markup=CANCEL_MARKUP)
        registered = asyncio.Event()
        tasks.append(asyncio.ensure_future(
            _handle_one_url(client, message, url, user_data, rkn_processing,
                            order=(message.id, idx), registered=registered)
        ))
        try:
            await asyncio.wait_for(registered.wait(), timeout=15)
        except asyncio.TimeoutError:
            pass
    await asyncio.gather(*tasks, return_exceptions=True)
