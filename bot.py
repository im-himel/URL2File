"""
Telegram URL-to-File Bot  —  Large-File Edition
================================================
• Files ≤ 50 MB  →  standard Bot API  (no extra creds needed)
• Files  > 50 MB →  Telethon MTProto  (requires API_ID + API_HASH)
• Max supported size: 4 GB

Environment variables
---------------------
BOT_TOKEN   – Telegram bot token from @BotFather          (required)
API_ID      – Telegram API id   from my.telegram.org      (required for >50 MB)
API_HASH    – Telegram API hash from my.telegram.org      (required for >50 MB)
"""

import os
import math
import asyncio
import aiohttp
import tempfile
import mimetypes
import logging
from pathlib import Path
from urllib.parse import urlparse, unquote

from telegram import Update, constants
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

# Telethon — optional; loaded at runtime so the bot starts even without it
try:
    from telethon import TelegramClient
    from telethon.sessions import StringSession
    TELETHON_AVAILABLE = True
except ImportError:
    TELETHON_AVAILABLE = False

# ── Logging ────────────────────────────────────────────────────────────────────
logging.basicConfig(
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ── Config ─────────────────────────────────────────────────────────────────────
BOT_TOKEN : str       = os.environ["BOT_TOKEN"]
API_ID    : int | None = int(os.environ["API_ID"])  if os.environ.get("API_ID")  else None
API_HASH  : str | None = os.environ.get("API_HASH")

TG_BOT_LIMIT    = 50  * 1024 * 1024         # 50 MB  — Bot API ceiling
TG_CLIENT_LIMIT =  4  * 1024 * 1024 * 1024  #  4 GB  — MTProto ceiling
CHUNK_SIZE      =  2  * 1024 * 1024          #  2 MB  download chunks
BAR_LEN         = 20

LARGE_UPLOAD_OK = TELETHON_AVAILABLE and bool(API_ID) and bool(API_HASH)

# ── Telethon singleton ─────────────────────────────────────────────────────────
_tl_client = None

async def _get_telethon() -> "TelegramClient":
    global _tl_client
    if _tl_client is None:
        _tl_client = TelegramClient(StringSession(), API_ID, API_HASH)
        await _tl_client.start(bot_token=BOT_TOKEN)
        logger.info("Telethon MTProto client started.")
    return _tl_client

# ── Helpers ────────────────────────────────────────────────────────────────────

def _bar(pct: float) -> str:
    filled = round(BAR_LEN * pct / 100)
    return "█" * filled + "░" * (BAR_LEN - filled)


def _human(n: int) -> str:
    if n == 0:
        return "0 B"
    units = ("B", "KB", "MB", "GB", "TB")
    i = int(math.floor(math.log(n, 1024)))
    return f"{n / 1024**i:.2f} {units[i]}"


def _filename_from_url(url: str, ct: str | None) -> str:
    path = unquote(urlparse(url).path)
    name = Path(path).name or "downloaded_file"
    if "." not in name and ct:
        ext = mimetypes.guess_extension(ct.split(";")[0].strip()) or ""
        name += ext
    return name


def _media_kind(filename: str, ct: str | None) -> str:
    mime = ct or mimetypes.guess_type(filename)[0] or ""
    if mime.startswith("image/"):  return "photo"
    if mime.startswith("video/"):  return "video"
    if mime.startswith("audio/"):  return "audio"
    return "document"


def _is_valid_url(url: str) -> bool:
    try:
        r = urlparse(url)
        return r.scheme in ("http", "https") and bool(r.netloc)
    except Exception:
        return False


async def _edit(msg, text: str) -> None:
    try:
        await msg.edit_text(text, parse_mode=constants.ParseMode.MARKDOWN)
    except Exception:
        pass


# ── Download (streaming) ───────────────────────────────────────────────────────

async def _download(url: str, dest: Path, status_msg) -> tuple[str, str, int]:
    """Stream-download url to dest. Returns (filename, content_type, size)."""
    hdrs    = {"User-Agent": "Mozilla/5.0 (TelegramFileBot/2.0)"}
    timeout = aiohttp.ClientTimeout(total=None, connect=30, sock_read=120)

    async with aiohttp.ClientSession(timeout=timeout) as sess:
        async with sess.get(url, headers=hdrs, allow_redirects=True) as resp:
            if resp.status != 200:
                raise ValueError(f"Server returned HTTP {resp.status}.")

            ct    = resp.headers.get("Content-Type", "")
            total = int(resp.headers.get("Content-Length", 0) or 0)

            cd_name = (
                resp.content_disposition.filename
                if resp.content_disposition and resp.content_disposition.filename
                else None
            )
            filename = cd_name or _filename_from_url(str(resp.url), ct)

            if total and total > TG_CLIENT_LIMIT:
                raise ValueError(
                    f"File is {_human(total)} — exceeds Telegram's 4 GB hard limit."
                )

            written = 0
            last_t  = 0.0
            loop    = asyncio.get_event_loop()

            with dest.open("wb") as fh:
                async for chunk in resp.content.iter_chunked(CHUNK_SIZE):
                    fh.write(chunk)
                    written += len(chunk)
                    now = loop.time()
                    if now - last_t >= 1.2:
                        last_t = now
                        if total:
                            pct  = written / total * 100
                            txt  = (
                                f"⬇️ *Downloading…*\n"
                                f"`[{_bar(pct)}]` {pct:.1f}%\n"
                                f"{_human(written)} / {_human(total)}"
                            )
                        else:
                            txt = f"⬇️ *Downloading…*\n`{_human(written)}` transferred"
                        await _edit(status_msg, txt)

            return filename, ct, written


# ── Upload — Bot API (≤ 50 MB) ────────────────────────────────────────────────

async def _upload_bot_api(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    fpath: Path, filename: str, ct: str, size: int, status_msg,
) -> None:
    kind = _media_kind(filename, ct)
    await _edit(status_msg,
        f"⬆️ *Uploading via Bot API…*\n📦 `{filename}` · {_human(size)}")

    kw = dict(
        chat_id       = update.effective_chat.id,
        caption       = f"📎 `{filename}`\n💾 {_human(size)}",
        parse_mode    = constants.ParseMode.MARKDOWN,
        read_timeout  = 600,
        write_timeout = 600,
        connect_timeout = 60,
    )
    with fpath.open("rb") as fh:
        if kind == "photo":
            await context.bot.send_photo(photo=fh, **kw)
        elif kind == "video":
            await context.bot.send_video(video=fh, **kw)
        elif kind == "audio":
            await context.bot.send_audio(audio=fh, **kw)
        else:
            await context.bot.send_document(document=fh, filename=filename, **kw)


# ── Upload — Telethon MTProto (up to 4 GB) ────────────────────────────────────

async def _upload_telethon(
    chat_id: int,
    fpath: Path, filename: str, ct: str, size: int, status_msg,
) -> None:
    tl   = await _get_telethon()
    kind = _media_kind(filename, ct)

    await _edit(status_msg,
        f"⬆️ *Uploading via MTProto…*\n"
        f"📦 `{filename}` · {_human(size)}\n"
        f"_Large file — please be patient…_")

    last_t = [0.0]
    loop   = asyncio.get_event_loop()

    def _progress(current: int, total: int) -> None:
        now = loop.time()
        if now - last_t[0] < 2.0:
            return
        last_t[0] = now
        pct = current / total * 100 if total else 0
        txt = (
            f"⬆️ *Uploading via MTProto…*\n"
            f"`[{_bar(pct)}]` {pct:.1f}%\n"
            f"{_human(current)} / {_human(total)}"
        )
        asyncio.ensure_future(_edit(status_msg, txt))

    await tl.send_file(
        chat_id,
        file              = str(fpath),
        caption           = f"📎 `{filename}`\n💾 {_human(size)}",
        parse_mode        = "markdown",
        progress_callback = _progress,
        force_document    = (kind == "document"),
    )


# ── Dispatcher ─────────────────────────────────────────────────────────────────

async def _upload(
    update: Update, context: ContextTypes.DEFAULT_TYPE,
    fpath: Path, filename: str, ct: str, size: int, status_msg,
) -> None:
    if size <= TG_BOT_LIMIT:
        await _upload_bot_api(update, context, fpath, filename, ct, size, status_msg)
    elif LARGE_UPLOAD_OK:
        await _upload_telethon(
            update.effective_chat.id, fpath, filename, ct, size, status_msg)
    else:
        raise ValueError(
            f"File is {_human(size)} and exceeds the 50 MB Bot API limit.\n\n"
            "To upload files up to *4 GB*, set the `API_ID` and `API_HASH` "
            "environment variables (get them at my.telegram.org)."
        )


# ── Command handlers ───────────────────────────────────────────────────────────

_cap = "up to *4 GB* via MTProto ✅" if LARGE_UPLOAD_OK else (
    "up to *50 MB* via Bot API\n"
    "_(add `API\\_ID` + `API\\_HASH` to unlock 4 GB uploads)_"
)

START_TEXT = f"""
👋 *Welcome to FileBot — Large-File Edition!*

Send me any *direct download URL* and I'll fetch the file and send it here.

📤 Upload capacity: {_cap}
📥 Download stream: up to 4 GB

*Supported:* documents, images, videos, audio

/start – this message  |  /help – tips
""".strip()

HELP_TEXT = """
ℹ️ *How to use FileBot*

1. Copy a *direct* file URL (links straight to the file).
2. Paste and send it here.
3. Watch the live progress bar — download then upload.

*Enabling 4 GB MTProto uploads:*
① Go to https://my.telegram.org → API development tools
② Copy your `api_id` and `api_hash`
③ Set `API_ID` and `API_HASH` as Railway environment variables
④ Redeploy — the bot will confirm "MTProto ✅" on /start

*Common errors:*
• HTTP 4xx/5xx  → server rejected the request
• "File too large" → over 4 GB Telegram hard cap
• Timeout → source server is too slow; retry
• Google Drive / Dropbox share pages are not direct links
""".strip()


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(START_TEXT, parse_mode=constants.ParseMode.MARKDOWN)


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(HELP_TEXT, parse_mode=constants.ParseMode.MARKDOWN)


# ── URL handler ────────────────────────────────────────────────────────────────

async def handle_url(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    url = (update.message.text or "").strip()

    if not _is_valid_url(url):
        await update.message.reply_text(
            "❌ That doesn't look like a valid `http(s)://` URL.\n"
            "Please send a direct download link.",
            parse_mode=constants.ParseMode.MARKDOWN,
        )
        return

    status_msg = await update.message.reply_text(
        "🔍 *Connecting…*", parse_mode=constants.ParseMode.MARKDOWN
    )

    tmp_dir  = Path(tempfile.mkdtemp())
    tmp_file = tmp_dir / "download"

    try:
        filename, ct, size = await _download(url, tmp_file, status_msg)
        named = tmp_dir / filename
        tmp_file.rename(named)
        await _upload(update, context, named, filename, ct, size, status_msg)
        await _edit(status_msg, f"✅ *Done!* `{filename}` ({_human(size)}) uploaded.")

    except ValueError as exc:
        await _edit(status_msg, f"❌ *Error:* {exc}")

    except aiohttp.ClientConnectorError as exc:
        await _edit(status_msg, f"❌ *Network error:* `{exc}`")

    except aiohttp.InvalidURL:
        await _edit(status_msg, "❌ *Invalid URL* — the link is malformed.")

    except asyncio.TimeoutError:
        await _edit(status_msg, "❌ *Timeout* — the download took too long.")

    except Exception as exc:
        logger.exception("Unhandled error for %s", url)
        await _edit(status_msg, f"❌ *Unexpected error:*\n`{type(exc).__name__}: {exc}`")

    finally:
        for f in tmp_dir.glob("*"):
            try: f.unlink()
            except Exception: pass
        try: tmp_dir.rmdir()
        except Exception: pass


# ── Entry point ────────────────────────────────────────────────────────────────

def main() -> None:
    logger.info(
        "FileBot starting | Large-upload (MTProto): %s",
        "ENABLED" if LARGE_UPLOAD_OK else "DISABLED — set API_ID + API_HASH",
    )

    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .read_timeout(600)
        .write_timeout(600)
        .connect_timeout(60)
        .pool_timeout(60)
        .build()
    )

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help",  cmd_help))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_url))

    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
