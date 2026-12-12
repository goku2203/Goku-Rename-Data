"""Shared file handling for Telegram and direct downloads."""

import asyncio
import json
import logging
import os
import re
import shutil
import tempfile
from string import Formatter
from pathlib import Path

from PIL import Image

from config import Config
from helper.utils import humanbytes, convert
from script import script

MEDIA_EXTENSIONS = {
    ".mkv",
    ".mp4",
    ".avi",
    ".webm",
    ".mov",
    ".m4v",
    ".ts",
    ".flv",
    ".wmv",
    ".mp3",
    ".m4a",
    ".flac",
    ".ogg",
    ".wav",
    ".aac",
    ".opus",
    ".mka",
}
RESERVE = 64 * 1024**2


def job_directory():
    root = Path("Renames").resolve()
    root.mkdir(exist_ok=True)
    return tempfile.TemporaryDirectory(dir=root)


def safe_name(name):
    clean = re.sub(r'[\\/:*?"<>|\x00-\x1f\x7f]', "", name).strip(" .")
    ext = Path(clean).suffix
    if len(ext) > 16:
        ext = ""
    stem = clean.removesuffix(ext).strip(" .") or "File"
    return stem[: 60 - len(ext)].rstrip(" .") + ext


def format_caption(template, name, size, duration):
    """Allow documented placeholders and escaped braces without format directives."""
    if not template:
        return f"**{name[:1000]}**"
    values = {
        "filename": name,
        "filesize": humanbytes(size),
        "duration": convert(duration),
    }
    pieces = []
    for literal, field, spec, conversion in Formatter().parse(template):
        pieces.append(literal)
        if field is not None:
            if field not in values or spec or conversion:
                raise ValueError("Use {filename}, {filesize} and {duration} only.")
            pieces.append(values[field])
    caption = "".join(pieces)
    if len(caption) > 1024:
        raise ValueError("Caption exceeds 1024 characters.")
    return caption


def download_limit(directory):
    return max(0, min(Config.MAX_UPLOAD, shutil.disk_usage(directory).free - RESERVE))


def resize_thumb(path):
    with Image.open(path) as image:
        image.thumbnail((320, 320))
        image.convert("RGB").save(path, "JPEG", quality=85)


async def thumbnail(client, file_id, directory):
    if file_id:
        try:
            path = await client.download_media(
                file_id, file_name=os.path.join(directory, ".thumb.jpg")
            )
            if path:
                await asyncio.to_thread(resize_thumb, path)
                return path
        except Exception:
            logging.warning("Could not prepare thumbnail")


async def _run(*args, timeout):
    proc = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL
    )
    try:
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout)
        return proc.returncode, stdout
    except BaseException:
        if proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
        await proc.wait()
        raise


async def prepare_media(file_path, audio_lang=None):
    """Return duration and replace the file only after a successful stream copy."""
    path = Path(file_path)
    if path.suffix.lower() not in MEDIA_EXTENSIONS:
        return 0
    duration = 0
    output = path.with_name(".meta" + path.suffix)
    # Never let the media parser retrieve remote resources.
    options = [
        "-v",
        "error",
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        "matroska,webm,mov,mp4,m4a,3gp,3g2,mj2,avi,mpegts,flv,asf,mp3,flac,ogg,wav,aac",
    ]
    try:
        code, data = await _run(
            "ffprobe",
            *options,
            "-of",
            "json",
            "-show_entries",
            "format=duration,format_name:stream=index,codec_type:stream_tags=language",
            str(path),
            timeout=30,
        )
        if code:
            return 0
        probe = json.loads(data)
        fmt = probe.get("format", {})
        if not set(fmt.get("format_name", "").split(",")) & {
            "matroska",
            "mov",
            "avi",
            "mpegts",
            "flv",
            "asf",
            "mp3",
            "flac",
            "ogg",
            "wav",
            "aac",
        }:
            return 0
        duration = int(float(fmt.get("duration") or 0))
        if path.stat().st_size > download_limit(path.parent):
            logging.warning("Skipping metadata due to limited disk space")
            return duration
        cmd = [
            "ffmpeg",
            "-nostdin",
            "-y",
            *options,
            "-i",
            str(path),
            "-c",
            "copy",
            "-map",
            "0",
        ]
        if audio_lang:
            for stream in probe.get("streams", []):
                language = stream.get("tags", {}).get("language", "")
                if (
                    stream["codec_type"] == "audio"
                    and language.lower() == audio_lang.lower()
                ):
                    cmd += [
                        "-disposition:a",
                        "0",
                        f"-disposition:{stream['index']}",
                        "default",
                    ]
                    break
        title = script.METADATA_TITLE
        cmd += [
            "-metadata",
            f"title={path.name}",
            "-metadata:s:v",
            f"title={path.name}",
        ]
        for key in ("author", "encoder", "uploader", "website", "artist", "notes"):
            cmd += ["-metadata", f"{key}={title}"]
        for kind in ("v", "a", "s"):
            cmd += [f"-metadata:s:{kind}", f"encoder={title}"]
            if kind != "v":
                cmd += [f"-metadata:s:{kind}", f"title={title}"]
        code, _ = await _run(*cmd, str(output), timeout=900)
        if not code and 0 < output.stat().st_size <= Config.MAX_UPLOAD:
            output.replace(path)
        else:
            logging.warning("Metadata copy failed, retaining original file")
    except (OSError, ValueError, asyncio.TimeoutError):
        logging.warning("Metadata unavailable, retaining original file")
    finally:
        output.unlink(missing_ok=True)
    return duration
