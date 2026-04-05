# 📦 Telegram File Bot — Large-File Edition

A Telegram bot that accepts any direct download URL, streams the file with a live progress bar, then uploads it to the same chat — supporting files up to **4 GB** via Telegram's MTProto protocol (Telethon).

---

## ✨ Feature overview

| Feature | Detail |
|---|---|
| **Dual upload path** | ≤ 50 MB → Bot API · > 50 MB → Telethon MTProto |
| **4 GB uploads** | Full MTProto support via Telethon |
| **Streaming download** | 2 MB chunks — constant RAM regardless of file size |
| **Live progress bar** | `[████████░░░░░░░░░░░░] 42%` with bytes transferred |
| **Smart media type** | Auto-detects photo / video / audio / document |
| **Graceful errors** | HTTP failures, invalid URLs, size exceeded, timeouts |
| **Auto-cleanup** | Temp file deleted immediately after upload |
| `/start` & `/help` | Built-in commands with capacity status |

---

## 🗂️ Files

```
telegram-bot/
├── bot.py            ← main async bot (Bot API + Telethon)
├── requirements.txt  ← python-telegram-bot + aiohttp + telethon
├── Dockerfile        ← slim Python 3.12 container
└── README.md         ← this file
```

---

## 🔑 Environment variables

| Variable | Required | Where to get it |
|---|---|---|
| `BOT_TOKEN` | ✅ Always | [@BotFather](https://t.me/BotFather) on Telegram |
| `API_ID` | For > 50 MB uploads | [my.telegram.org](https://my.telegram.org) → API development tools |
| `API_HASH` | For > 50 MB uploads | Same page as `API_ID` |

Without `API_ID` / `API_HASH` the bot still works perfectly for files up to 50 MB.

---

## 🚀 Deploy on Railway

### Step 1 — Create a Telegram bot

1. Open Telegram → message [@BotFather](https://t.me/BotFather)
2. Send `/newbot`, follow the prompts
3. Copy the **bot token** (`123456:ABC-DEF…`)

### Step 2 — Get MTProto credentials _(optional, for > 50 MB)_

1. Go to [my.telegram.org](https://my.telegram.org) and log in with your phone number
2. Click **API development tools**
3. Fill in the form (App name / platform don't matter)
4. Copy `api_id` (integer) and `api_hash` (hex string)

### Step 3 — Push to GitHub

Create a repository and push all four files.

### Step 4 — Create Railway project

1. [railway.app](https://railway.app) → **New Project** → **Deploy from GitHub repo**
2. Select your repository — Railway auto-detects the `Dockerfile`

### Step 5 — Set environment variables

In your Railway service → **Variables** tab:

```
BOT_TOKEN = 123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11    ← always required
API_ID    = 1234567                                        ← for >50 MB uploads
API_HASH  = abc123def456abc123def456abc123de               ← for >50 MB uploads
```

### Step 6 — Deploy

Railway builds and starts automatically. In the deploy logs you should see:

```
FileBot starting | Large-upload (MTProto): ENABLED
```

Or if `API_ID`/`API_HASH` are not set:

```
FileBot starting | Large-upload (MTProto): DISABLED — set API_ID + API_HASH
```

Send `/start` to your bot in Telegram to confirm the capacity shown.

---

## 🐳 Run locally with Docker

```bash
docker build -t tgfilebot .

docker run \
  -e BOT_TOKEN="your_bot_token" \
  -e API_ID="your_api_id" \
  -e API_HASH="your_api_hash" \
  tgfilebot
```

## 🐍 Run locally without Docker

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

export BOT_TOKEN="your_bot_token"
export API_ID="your_api_id"
export API_HASH="your_api_hash"

python bot.py
```

---

## 📋 Commands

| Command | Description |
|---|---|
| `/start` | Welcome + current upload capacity |
| `/help` | Tips, MTProto setup, error guide |
| _(any URL)_ | Download and upload the file |

---

## ⚖️ Upload size limits explained

| Method | Limit | When used |
|---|---|---|
| Bot API | 50 MB | File ≤ 50 MB, or MTProto not configured |
| Telethon MTProto | **4 GB** | File > 50 MB **and** `API_ID`/`API_HASH` set |
| Hard cap | 4 GB | Telegram's absolute limit for any client |

---

## 🔒 Security notes

- Container runs as **non-root** (`botuser`)
- Temp files live in the OS temp dir and are deleted after every upload
- No data is persisted — Railway's ephemeral filesystem is fine
- `API_ID` / `API_HASH` are your personal Telegram credentials; keep them secret

---

## 🧩 Extending the bot

### Restrict to specific users / groups
In `handle_url()`, check `update.effective_user.id` against an allow-list stored in an env var.

### Custom download headers (auth)
Add `Authorization`, `Cookie`, or other headers inside `_download()` → the `hdrs` dict.

### Webhook mode (instead of polling)
Replace `app.run_polling(…)` with `app.run_webhook(…)` and set `WEBHOOK_URL` on Railway.

---

## 📄 License

MIT
