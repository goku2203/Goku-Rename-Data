# pyrogram imports
from pyrogram import Client, filters
from pyrogram.enums import MessageMediaType
from pyrogram.file_id import FileId
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, ForceReply

from helper.media import download_limit, format_caption, job_directory, prepare_media, safe_name, thumbnail
# bots imports
from helper.utils import progress_for_pyrogram, humanbytes, QueueSlot, QUEUE_CANCEL_MARKUP, run_cancellable, safe_delete
from helper.database import goku_stark
from config import Config
from script import script
from plugins.auto_rename import EnhancedAutoRenamer
from plugins.post_forward import send_post_for_title, discard_post, confirm_post, announce_post, finish_post, auto_delete

# extra imports
import logging
import os, time

UPLOAD_TEXT = """Uploading Started...."""
DOWNLOAD_TEXT = """Download Started..."""
DUMP_STICKER_ID = "CAACAgUAAxkBAAFV0UBqycw4qxCyJ5mQX5vaagAByfx3bXAAAtcWAAKfJ8FVz-LGkVxoORY9BA"

app = (Client("4gb_FileRenameBot", api_id=Config.API_ID, api_hash=Config.API_HASH,
              session_string=Config.STRING_SESSION, no_updates=True, workers=1)
       if Config.STRING_SESSION else None)


def source_name(media):
    name = media.file_name or "File"
    if "." not in name:
        name += {"audio/mpeg": ".mp3", "video/mp4": ".mp4"}.get(media.mime_type, ".mkv")
    return name


@Client.on_message(filters.private & (filters.audio | filters.document | filters.video))
async def rename_start(client, message):
    user_id  = message.from_user.id
    rkn_file = getattr(message, message.media.value)
    if (rkn_file.file_size or 0) > Config.MAX_UPLOAD:
        return await message.reply_text("File exceeds the configured Telegram upload limit.")
    filename = source_name(rkn_file)
    filesize = humanbytes(rkn_file.file_size)
    mime_type = rkn_file.mime_type or "application/octet-stream"
    extension_type = mime_type.split('/')[0]
    
    settings = await goku_stark.get_user_data(user_id) or {}
    upload_type = settings.get("upload_type")
    rename_mode = settings.get("rename_mode", "auto")
    
    dcid = "—"
    if rename_mode != "auto" or not upload_type:
        try:
            dcid = FileId.decode(rkn_file.file_id).dc_id
        except (ValueError, TypeError):
            pass

    # Auto Mode Logic
    if rename_mode == "auto":
        if upload_type:
            class DummyUpdate:
                def __init__(self, msg, usr, u_type):
                    self.message = msg
                    self.data = f"upload#{u_type}"
                    self.from_user = usr
                    
            processing_msg = await message.reply("`Please Wait...`", reply_to_message_id=message.id)
            processing_msg.reply_to_message = message
            actual_type = "document" if upload_type == "doc" else "video"
            dummy_update = DummyUpdate(processing_msg, message.from_user, actual_type)
            await upload_doc(client, dummy_update)
            return
        else:
            button = [[InlineKeyboardButton("📁 Dᴏᴄᴜᴍᴇɴᴛ",callback_data = "upload#document")]]
            if message.media in [MessageMediaType.VIDEO, MessageMediaType.DOCUMENT]:
                button.append([InlineKeyboardButton("🎥 Vɪᴅᴇᴏ", callback_data = "upload#video")])
            elif message.media == MessageMediaType.AUDIO:
                button.append([InlineKeyboardButton("🎵 Aᴜᴅɪᴏ", callback_data = "upload#audio")])
                
            await message.reply(
                text=script.FILE_INFO_TXT.format(filename, extension_type.upper(), filesize, mime_type, dcid),
                reply_to_message_id=message.id,
                reply_markup=InlineKeyboardMarkup(button)
            )
            return

    # Manual Mode Logic
    await message.reply(
        text=script.MANUAL_RENAME_TXT.format(filename, extension_type.upper(), filesize, mime_type, dcid),
        reply_to_message_id=message.id,
        reply_markup=ForceReply(True)
    )

@Client.on_message(filters.private & filters.text & filters.reply & filters.regex(r"^(?!/|https?://)"))
async def custom_rename_handler(client, message):
    prompt_msg = message.reply_to_message
    
    if (not prompt_msg or not prompt_msg.text or not prompt_msg.from_user
            or prompt_msg.from_user.id != client.me.id
            or not prompt_msg.text.startswith("Reply with the new file name")):
        message.continue_propagation()
    
    file_msg = prompt_msg.reply_to_message
    if not file_msg or not file_msg.media:
        file_msg = await client.get_messages(message.chat.id, prompt_msg.reply_to_message_id)
        if not file_msg or not file_msg.media:
            return await message.reply_text("❌ Original file not found! Please send the file again.")
            
    custom_name = message.text
    user_id = message.from_user.id
    
    upload_type = await goku_stark.get_upload_type(user_id)
    if not upload_type:
        return await message.reply_text("❌ Default Output Format set aagala!\n\nFirst `/set_type` Use the command to select **Document** or **Video**, then send your file.")
        
    processing_msg = await client.send_message(message.chat.id, "`Please Wait...`")
    
    try:
        await prompt_msg.delete()
        await message.delete()
    except:
        pass
    
    processing_msg.reply_to_message = file_msg 
    actual_type = "document" if upload_type == "doc" else "video"
    
    class DummyUpdate:
        def __init__(self, msg, usr, u_type, c_name):
            self.message = msg
            self.data = f"upload#{u_type}"
            self.from_user = usr
            self.custom_name = c_name
            
    dummy = DummyUpdate(processing_msg, message.from_user, actual_type, custom_name)
    await upload_doc(client, dummy)

async def upload_files(bot, sender_id, upload_type, file_path, ph_path, caption, duration, rkn_processing):
    try:
        if not os.path.exists(file_path):
            return None, f"File not found: {file_path}"
                    
        real_filename = os.path.basename(file_path)
                    
        if upload_type == "document":
            filw = await bot.send_document(
                sender_id,
                document=file_path,
                file_name=real_filename,
                thumb=ph_path,
                caption=caption,
                progress=progress_for_pyrogram,
                progress_args=("**📤 Upload Started...**", rkn_processing, time.time(), real_filename))
        
        elif upload_type == "video":
            filw = await bot.send_video(
                sender_id,
                video=file_path,
                file_name=real_filename,
                caption=caption,
                thumb=ph_path,
                duration=duration,
                progress=progress_for_pyrogram,
                progress_args=(UPLOAD_TEXT, rkn_processing, time.time(), real_filename))
        
        elif upload_type == "audio":
            filw = await bot.send_audio(
                sender_id,
                audio=file_path,
                file_name=real_filename,
                caption=caption,
                thumb=ph_path,
                duration=duration,
                progress=progress_for_pyrogram,
                progress_args=(UPLOAD_TEXT, rkn_processing, time.time(), real_filename))
        else:
            return None, f"Unknown upload type: {upload_type}"
        
        if not filw:
            return None, "Telegram did not confirm the upload."
        return filw, None
        
    except Exception as e:
        return None, str(e)

async def deliver_file(bot, target, upload_type, path, thumb, caption, duration, msg):
    args = (upload_type, path, thumb, caption, duration, msg)
    if os.path.getsize(path) <= Config.BOT_UPLOAD_LIMIT:
        return await upload_files(bot, target, *args)
    if not app or not Config.LOG_CHANNEL:
        return None, "Premium session and private log channel required."
    staged, error = await upload_files(app, Config.LOG_CHANNEL, *args)
    if error:
        return None, error
    try:
        delivered = await bot.copy_message(target, staged.chat.id, staged.id)
        return delivered, None if delivered else "Telegram copy failed."
    finally:
        try:
            await bot.delete_messages(staged.chat.id, staged.id)
        except Exception:
            logging.warning("Unable to remove staged Premium upload")


renamer = EnhancedAutoRenamer()

async def _upload_doc_impl(bot, update, state=None):
    """
    QUEUE: lock download -> poster -> upload -> confirm/discard MUZHUSA hold pannum.
    Appo 3 file / 3 link anuppinaalum ORE NERATHULA ORU file mattum process aagum:
        poster1 -> file1 -> poster2 -> file2 -> poster3 -> file3   (3 poster munnadi pogaadhu)
    """
    if state is None:
        state = {}

    original = update.message.reply_to_message
    _oid = getattr(original, "id", None)
    async with QueueSlot(update.message, "File", QUEUE_CANCEL_MARKUP,
                         order=(_oid, 0) if _oid else None):
        try:
            await update.message.edit("`🔄 Processing Started...`", reply_markup=QUEUE_CANCEL_MARKUP)
        except Exception:
            pass
        ok = False
        try:
            with job_directory() as directory:
                result = await _upload_doc_inner(bot, update, directory, state)
            ok = bool(result)
            return result
        finally:
            # lock release aagura MUNNADIYE post confirm / delete -> adutha file-ku correct state kidaikkum
            await finish_post(bot, state, ok or state.get("done"))


async def _upload_doc_inner(bot, update, directory, state):
    rkn_processing = update.message
    user_id = int(update.message.chat.id)

    file = update.message.reply_to_message
    if not file or not file.media:
        await rkn_processing.edit("Error: Original file message is missing or deleted! Please resend the file.")
        return False
    media = getattr(file, file.media.value)
    
    custom_name = getattr(update, "custom_name", None)
    user_data = await goku_stark.get_user_data(user_id) or {}
    
    raw_ext = source_name(media).rsplit(".", 1)[-1].strip()
    if not raw_ext:
        raw_ext = "mkv"

    if custom_name:
        new_name = custom_name.replace("_", " ")
        if "." not in new_name:
            info = renamer.extract_all_info(media.file_name) if media.file_name else {}
            ext = (info.get('extension') or raw_ext or "mkv").lstrip(".").strip()
            new_name += f".{ext}"
            
        final_caption_name = new_name
        new_filename = new_name
        post_title = renamer.extract_all_info(new_name).get('title')
    else:
        # --- NEW FEATURE: Filename la underlines irunthu box illana, Caption a check panra logic ---
        input_name = source_name(media)

        if file.caption:
            # 1. Caption la 'File Name:' nu irukka nu check pannum
            if "File Name:" in file.caption:
                for line in file.caption.split('\n'):
                    if "File Name:" in line:
                        input_name = line.split("File Name:")[1].strip()
                        break
            # 2. Illana, file_name la box illama, caption starting la box '[' iruntha athai eduthukkum
            elif not input_name.strip().startswith("["):
                first_line = file.caption.split('\n')[0].strip()
                if first_line.startswith("["):
                    input_name = first_line

        # Ippo pudhu source_name a vechu info extract pannum (Toons box automatic a remove aagidum)
        info = renamer.extract_all_info(input_name)
        
        # Caption-la irunthu Season, Quality, extra details thedi yedukkum logic
        if file.caption:
            caption_info = renamer.extract_all_info(file.caption.replace("\n", " "))
            for key, value in caption_info.items():
                if key not in ["title", "original_name", "extension"] and not info.get(key) and value:
                    info[key] = value
                    
        post_title = info.get('title')   # prefix & S01 naduvula irukkura name (post thedurathukku)

        format_template = user_data.get('format_template', "{filename}")
        if format_template is None:
            format_template = "{filename}"

        prefix = user_data.get('prefix', None)
        suffix = user_data.get('suffix', None)
        ext_str = (info.get('extension') or raw_ext or 'mkv').lstrip('.').strip()
        if not ext_str:
            ext_str = 'mkv'
        info['extension'] = ext_str

        # --- 1. CAPTION GENERATION (Full Format Template Applied) ---
        cap_info = info.copy()
        for k, v in cap_info.items():
            if isinstance(v, str) and k != 'extension':
                cap_info[k] = v.replace("_", " ")
        
        full_caption_name = renamer.apply_format_template(cap_info, format_template)
        if not full_caption_name.endswith(f".{ext_str}"):
            full_caption_name += f".{ext_str}"

        if "." in full_caption_name:
            cap_base = full_caption_name.rsplit('.', 1)[0]
            cap_ext = f".{full_caption_name.rsplit('.', 1)[1]}"
        else:
            cap_base = full_caption_name
            cap_ext = ""
            
        cap_base = cap_base.replace("_", " ")
            
        if prefix:
            cap_base = f"{prefix} {cap_base}"
        if suffix:
            cap_base = f"{cap_base} {suffix}"
            
        final_caption_name = f"{cap_base}{cap_ext}"
        final_caption_name = " ".join(final_caption_name.split())

        # --- 2. FILENAME GENERATION (Total 60 Characters Limit) ---
        # Prefix, Suffix la irukka underlines azhiyathu. Title, S, E, Q la ulla underlines space aagum.
        title_str = info.get('title', '').replace("_", " ")
        season_str = info.get('season', '').replace("_", " ")
        episode_str = info.get('episode', '').replace("_", " ")
        quality_str = info.get('quality', '').replace("_", " ")
        
        prefix_str = prefix if prefix else ""
        suffix_str = suffix if suffix else ""
        se_str = f"{season_str}{episode_str}"

        # Total 60 characters limit logic
        parts_except_title = []
        if prefix_str: parts_except_title.append(prefix_str)
        if se_str: parts_except_title.append(se_str)
        if quality_str: parts_except_title.append(quality_str)
        if suffix_str: parts_except_title.append(suffix_str)
        
        # Calculate extra length (prefix + SE + quality + extension + spaces)
        extra_len = sum(len(p) for p in parts_except_title) + len(parts_except_title)
        ext_len = len(ext_str) + 1 if ext_str else 0
        
        max_title_len = 60 - extra_len - ext_len
        
        # Cut the title so the entire filename exactly fits 60 characters
        if max_title_len > 0 and len(title_str) > max_title_len:
            title_str = title_str[:max_title_len].strip()
        elif max_title_len <= 0:
            title_str = ""

        file_name_parts = []
        if prefix_str: file_name_parts.append(prefix_str)
        if title_str: file_name_parts.append(title_str)
        if se_str: file_name_parts.append(se_str)
        if quality_str: file_name_parts.append(quality_str)
        if suffix_str: file_name_parts.append(suffix_str)
            
        file_name_core = " ".join(file_name_parts)
        file_name_core = " ".join(file_name_core.split()) # Extra spaces remove panrom

        if not file_name_core.lower().endswith(f".{ext_str.lower()}"):
            new_filename = f"{file_name_core}.{ext_str}"
        else:
            new_filename = file_name_core

        if "." not in new_filename:
            new_filename = f"{new_filename}.{ext_str}"

        # User-oda auto-rename format padi filename (60 char limit-oda). Mudiyala na mela irukkura pazhaya filename use aagum.
        tpl_filename = renamer.build_filename(info, format_template, prefix, suffix, ext_str, limit=60)
        if tpl_filename:
            new_filename = tpl_filename

    new_filename = safe_name(new_filename)
    final_file_path = os.path.join(directory, new_filename)
    if (media.file_size or 0) > download_limit(directory):
        await rkn_processing.edit("File exceeds upload limit or available disk space.")
        return False
    try:
        downloaded = await bot.download_media(
            message=file, file_name=final_file_path, progress=progress_for_pyrogram,
            progress_args=("**📥 Download Started...**", rkn_processing, time.time(), new_filename)
        )
    except Exception:
        downloaded = None
    if (not downloaded or not os.path.isfile(final_file_path)
            or not os.path.getsize(final_file_path)
            or (media.file_size and os.path.getsize(final_file_path) != media.file_size)):
        await rkn_processing.edit("Download incomplete. Please retry.")
        return False

    await rkn_processing.edit("`Adding Metadata...`", reply_markup=QUEUE_CANCEL_MARKUP)
    duration = await prepare_media(final_file_path, user_data.get("audio_lang"))
    try:
        caption = format_caption(user_data.get("caption"), final_caption_name,
                                 os.path.getsize(final_file_path), duration)
    except ValueError as exc:
        await rkn_processing.edit(f"Invalid caption. Update /set_caption. {exc}")
        return False
    c_thumb = user_data.get("file_id")
    thumb_id = c_thumb or (media.thumbs[0].file_id if media.thumbs else None)
    ph_path = await thumbnail(bot, thumb_id, directory)

    upload_type = update.data.split("#")[1]
    
    dump_id = user_data.get("dump_id")
    dump_status = user_data.get("dump_status")

    # --- POST FORWARD: upload start aagum pothu, file-ku MUNNADI title post-a dump-ku anuppum ---
    post_target = int(dump_id) if (dump_id and dump_status) else update.message.chat.id
    posted, post_note = await send_post_for_title(bot, post_title, post_target, user_id, user_data)
    state['post'] = posted
    await announce_post(bot, update.message.chat.id, post_title, posted, post_note)   # bot chat-la 10s notice

    _, error = await deliver_file(
        bot, post_target, upload_type, final_file_path, ph_path, caption, duration, rkn_processing
    )
    if error:
        await rkn_processing.edit(f"Upload Error: {error}")
        return False

    state["done"] = True
    if dump_id and dump_status:
        try:
            await bot.send_sticker(chat_id=post_target, sticker=DUMP_STICKER_ID)
        except Exception:
            pass
    await safe_delete(file)
    try:
        await rkn_processing.edit(script.DUMP_SENT_TXT if dump_id and dump_status else script.UPLOAD_SUCCESS_TXT)
    except Exception:
        pass
    auto_delete(rkn_processing, delay=5)
    return True


async def upload_doc(bot, update):
    """Cancel-support wrapper: Cancel click -> download/upload stop, temp files delete, message close."""
    msg = update.message
    cancelled = False
    result = None
    state = {}
    try:
        result, cancelled = await run_cancellable(msg, _upload_doc_impl(bot, update, state))
    except Exception:
        logging.exception("File job failed")
        if not state.get("done"):
            await msg.edit("Could not finish processing. Please try again.")
        return False
    finally:
        # Upload cancel / fail aana forward pannina post-a dump-la irunthu eduthidum
        if state.get('post'):
            if cancelled or not result:
                await discard_post(bot, state['post'])
            else:
                await confirm_post(state['post'])

    if cancelled:
        try:
            await msg.edit("❌ **Process Cancelled.**")
            auto_delete(msg, delay=3)
        except Exception:
            pass
        return False
    return result

@Client.on_message(filters.private & filters.command("set_type"))
async def set_media_cmd(client, message):
    user_id = message.from_user.id
    current_type = await goku_stark.get_upload_type(user_id)
    
    if current_type == "doc":
        status = "DOCUMENT"
    elif current_type == "video":
        status = "VIDEO"
    else:
        status = "NOT SET"

    buttons = [
        [
            InlineKeyboardButton("📁 Document", callback_data="set_type_doc"),
            InlineKeyboardButton("🎥 Video", callback_data="set_type_video")
        ],
        [
            InlineKeyboardButton("✖️ Cancel", callback_data="close")
        ]
    ]
    await message.reply_text(
        f"**Current Status:** `{status}`\n\n**Select Default Output Format:**\n\nThe file will be automatically renamed using the format you select here.",
        reply_markup=InlineKeyboardMarkup(buttons),
        reply_to_message_id=message.id
    )

@Client.on_callback_query(filters.regex(r"^set_type_"))
async def set_type_callback(client, callback_query):
    user_id = callback_query.from_user.id
    data = callback_query.data
    
    if data == "set_type_doc":
        await goku_stark.set_upload_type(user_id, "doc")
        await callback_query.answer("✅ Default Output set to: DOCUMENT", show_alert=True)
    elif data == "set_type_video":
        await goku_stark.set_upload_type(user_id, "video")
        await callback_query.answer("✅ Default Output set to: VIDEO", show_alert=True)
        
    try:
        await callback_query.message.delete()
        if callback_query.message.reply_to_message:
            await callback_query.message.reply_to_message.delete()
    except:
        pass

@Client.on_message(filters.private & filters.command("mode"))
async def set_mode_cmd(client, message):
    user_id = message.from_user.id
    current_mode = await goku_stark.get_rename_mode(user_id) 
    
    buttons = [
        [
            InlineKeyboardButton("🤖 Auto Rename", callback_data="rename_mode_auto"),
            InlineKeyboardButton("✍️ Manual Rename", callback_data="rename_mode_manual")
        ],
        [
            InlineKeyboardButton("✖️ Cancel", callback_data="close")
        ]
    ]
    await message.reply_text(
        f"**Select Rename Mode:**\n\n**Current Mode:** `{current_mode.upper()}`\n\n**Auto Rename** - The file will be renamed automatically.\n**Manual Rename** - The bot will wait until you enter a new name.",
        reply_markup=InlineKeyboardMarkup(buttons),
        reply_to_message_id=message.id
    )

@Client.on_callback_query(filters.regex(r"^rename_mode_"))
async def rename_mode_callback(client, callback_query):
    user_id = callback_query.from_user.id
    data = callback_query.data
    
    if data == "rename_mode_auto":
        await goku_stark.set_rename_mode(user_id, "auto")
        await callback_query.answer("✅ Mode set to: AUTO RENAME", show_alert=True)
    elif data == "rename_mode_manual":
        await goku_stark.set_rename_mode(user_id, "manual")
        await callback_query.answer("✅ Mode set to: MANUAL RENAME", show_alert=True)
        
    try:
        await callback_query.message.delete()
        if callback_query.message.reply_to_message:
            await callback_query.message.reply_to_message.delete()
    except:
        pass

# --- Prefix and Suffix Commands ---

@Client.on_message(filters.private & filters.command("set_prefix"))
async def set_prefix_cmd(client, message):
    if len(message.command) == 1:
        msg = await message.reply_text("**Example:** `/set_prefix @Goku_Stark`")
        auto_delete(message, msg, delay=5)
        return
    prefix = message.text.split(" ", 1)[1]
    await goku_stark.set_prefix(message.from_user.id, prefix)
    msg = await message.reply_text(f"✅ Prefix set to: `{prefix}`")
    auto_delete(message, msg, delay=5)

@Client.on_message(filters.private & filters.command("del_prefix"))
async def del_prefix_cmd(client, message):
    await goku_stark.set_prefix(message.from_user.id, None)
    msg = await message.reply_text("❌ Prefix deleted.")
    auto_delete(message, msg, delay=5)

@Client.on_message(filters.private & filters.command("set_suffix"))
async def set_suffix_cmd(client, message):
    if len(message.command) == 1:
        msg = await message.reply_text("**Example:** `/set_suffix @Goku_Stark`")
        auto_delete(message, msg, delay=5)
        return
    suffix = message.text.split(" ", 1)[1]
    await goku_stark.set_suffix(message.from_user.id, suffix)
    msg = await message.reply_text(f"✅ Suffix set to: `{suffix}`")
    auto_delete(message, msg, delay=5)

@Client.on_message(filters.private & filters.command("del_suffix"))
async def del_suffix_cmd(client, message):
    await goku_stark.set_suffix(message.from_user.id, None)
    msg = await message.reply_text("❌ Suffix deleted.")
    auto_delete(message, msg, delay=5)
