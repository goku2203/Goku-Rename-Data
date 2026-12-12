<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:0f0c29,50:302b63,100:24243e&height=230&section=header&text=GOKU%20RENAME%20BOT&fontSize=58&fontColor=ffffff&animation=fadeIn&fontAlignY=38&desc=Rename%20%E2%80%A2%20Thumbnail%20%E2%80%A2%20Poster%20%E2%80%A2%20Upload%20%E2%80%A2%20Automate&descAlignY=60&descSize=18" width="100%"/>

<a href="https://git.io/typing-svg">
  <img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=600&size=22&duration=3000&pause=900&color=00D9FF&center=true&vCenter=true&width=700&lines=%E2%9A%A1+Lightning-fast+Telegram+File+Renamer;%F0%9F%A4%96+Smart+Auto+Rename+%2B+Manual+Rename;%F0%9F%8E%A8+18+Poster+%26+Thumbnail+Designs;%F0%9F%94%97+Direct+URL+Uploader;%F0%9F%93%A2+Auto+Post%3A+Poster+%E2%86%92+Dump+%E2%86%92+File;%F0%9F%91%91+Crafted+by+Goku+Stark" alt="Typing SVG" />
</a>

<br/>

![Forks](https://img.shields.io/github/forks/goku2203/Goku-Rename-Data?style=for-the-badge&color=7b2ff7&logo=github)
![Stars](https://img.shields.io/github/stars/goku2203/Goku-Rename-Data?style=for-the-badge&color=f7b32b&logo=github)
![Issues](https://img.shields.io/github/issues/goku2203/Goku-Rename-Data?style=for-the-badge&color=ff4d6d&logo=github)
![License](https://img.shields.io/github/license/goku2203/Goku-Rename-Data?style=for-the-badge&color=00c6ff)

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Pyrofork](https://img.shields.io/badge/Pyrofork-2.3.69-2CA5E0?style=for-the-badge&logo=telegram&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-Motor-47A248?style=for-the-badge&logo=mongodb&logoColor=white)
![FFmpeg](https://img.shields.io/badge/FFmpeg-Powered-007808?style=for-the-badge&logo=ffmpeg&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?style=for-the-badge&logo=docker&logoColor=white)

<br/>

[![Telegram Channel](https://img.shields.io/badge/Telegram-@Goku__Stark-26A5E4?style=for-the-badge&logo=telegram&logoColor=white)](https://t.me/Goku_Stark)
[![GitHub](https://img.shields.io/badge/GitHub-goku2203-181717?style=for-the-badge&logo=github&logoColor=white)](https://github.com/goku2203)

### 👑 Developer: **Goku Stark**

</div>

---

## 📖 About

**Goku Rename Bot** is a powerful, feature-packed **Telegram file renamer** built with **Pyrofork + MongoDB + FFmpeg**.
Send a file or a direct link, and the bot cleans the name, applies your prefix / suffix / format, adds your thumbnail & caption, and uploads it back — fast, with a live progress bar.

It also ships with a **Movie / Series Poster Generator** (TMDB powered, 18 designs + custom watermark) and a beautiful **live web status dashboard**.

📤 **New:** **Export / Import Settings** — copy all your settings to another account in one file.

📢 **Auto Post** finds the matching *image + caption* post of your title in your own channel and drops it in your dump channel **right before the file** — fully automatic.

---

## ✨ Features

### 🔁 Renaming
| Feature | Description |
|---|---|
| 🤖 **Auto Rename** | Smart parser cleans junk from file names — `[tags]`, website domains, `@usernames`, zero-width characters — and detects **Season / Episode** (`S01E05`) and **Quality** (`720p`, `1080p`…) |
| ✍️ **Manual Rename** | Bot waits for you to type the new name |
| 🔀 **Rename Mode Switch** | Toggle Auto ↔ Manual anytime with `/mode` |
| 🧩 **Custom Format Template** | Build your own naming pattern with `/autorename` |
| 🏷️ **Prefix & Suffix** | Add your own tag before / after every file name |
| 📏 **Safe Filename Length** | Names are trimmed automatically so uploads never fail |
| 📦 **Many Formats** | mkv, mp4, avi, webm, mov, mp3, flac, zip, rar, 7z, pdf, apk, srt, ass, images & more |

### 📤 Upload & Output
| Feature | Description |
|---|---|
| 🎥 **Video ↔ Document ↔ Audio** | Choose output type per file, or set a default with `/set_type` |
| 🔗 **Direct URL Uploader** | Paste any direct `http(s)` link — the bot shows **URL Verified ✅**, then an animated **Downloading…** (with progress bar) and **Adding Metadata…**, renames and uploads it. Cancel button works at every step |
| 🖼️ **Permanent Thumbnail** | Send a photo once, it is used on every upload. Your photo and the "saved" message are deleted after 10 seconds — the thumbnail stays saved |
| 📝 **Custom Caption** | Variables supported: `{filename}`, `{filesize}`, `{duration}` |
| 🗂️ **Dump Channel** | Auto-forward every finished file to your own channel with `/dump` |
| 🐘 **Big File Support** | Up to **4 GB** with a Premium `STRING_SESSION` |
| ⏳ **Smart Queue + Progress Bar** | One file at a time, live speed / ETA / percentage |

### 📢 Auto Post (Poster → Dump → File)

**Flow:** 🖼️ Poster post → 🗂️ Dump channel → 📁 File

Send a file or a link. When the **upload starts** (after the download is finished), the bot reads the **title** from the file name — the name between your prefix and `S01` (any season) — finds that title's **image + caption post** in your **Post Channel**, and puts it in your **dump channel first**. The finished file follows right after it.

| Feature | Description |
|---|---|
| 🔎 **Smart Title Match** | Uses the same cleaning as Auto Rename, so the output name you see on the download progress message is exactly what gets searched. Exact match first, then "starts with", then "contains". If two posts match, the **oldest** one is used |
| 🖼️ **Poster Before File** | The post is copied (no "Forwarded from" tag) to your dump channel, and only then the file is uploaded there |
| ⛔ **Cancel-Safe** | Cancel while **downloading** → nothing is sent. Cancel or fail while **uploading** → the post is removed from dump automatically |
| ♻️ **No Duplicate Posts** | Cancel and resend the same name with a different link → still only **one** post. A leftover post (failed delete / restart) is cleaned on the next upload of that title |
| 🔁 **Post Mode** | **Every File** = a post before each file · **Once per Series** = one post per title; episodes uploading at the same time share it |
| 📡 **Post Channel From The Bot** | Set or change it anytime with `/post_channel -100xxxxxxxxxx` — saved permanently in MongoDB, no redeploy, no code edit |
| 🎚️ **ON / OFF Switch** | Toggle in `/settings` or with `/autopost on` · `/autopost off` |
| 🧹 **Auto Delete** | Command replies (success / failed) clean themselves after 10 seconds. Posts in your channel are **never** deleted |
| 🆓 **Render Free-Friendly** | Posts are indexed in MongoDB (survives restarts), new posts are picked up live, and no `STRING_SESSION` is needed |

<details>
<summary>⚙️ <b>Auto Post setup (one time)</b></summary>

<br/>

1. Create a channel and post your **image + caption** for each title (the title should be in the caption, e.g. the first line).
2. Add the bot to that channel as **Admin**.
3. Send the channel ID to the bot (admin only):

```text
/post_channel -1001234567890
```

4. Make sure your **Dump Channel** is set and ON (`/dump`, `/settings`).
5. Send a file or a link — the post goes first, then the file. ✅

If no matching post is found, the upload is **not** blocked — it continues and the final message shows a small warning.

</details>

### 🎵 Media Tools (FFmpeg)
| Feature | Description |
|---|---|
| 🌐 **Audio Language Priority** | Make **Tamil / Telugu / Hindi / English / Malayalam** the default audio track automatically |
| 🧼 **Custom Metadata** | Rewrites title, author, encoder & stream tags with your own branding |

### 🎨 Poster & Thumbnail Generator
| Feature | Description |
|---|---|
| 🎬 **TMDB Powered** | Search any movie or TV show with `/poster` (or `/p`) |
| 🖼️ **Backdrop Browser** | Flip through backdrops with **◀️ Prev / Next ▶️** |
| 🎨 **18 Premium Designs** | Cyber Glow, Cinematic Prime, Vision Glass, Tokyo Action, Aurora Horizon, Anime Opening, Cyber Logo, Blade Slash, Golden Hour, Liquid Glass, Comic Pop, Neon Tokyo, Sakura Dream, Mega Score, Rising Sun, Sticker Pop, Manga Panel, Clean Minimal |
| 💧 **Custom Watermark** | Your own name + adjustable size (`/set_watermark`) |
| ⚡ **One-Tap Generate** | Plain image or fully styled design in a single click |
| 🧹 **Auto Delete** | Poster messages clean themselves after 1 hour |

### 🛡️ Admin & Security
| Feature | Description |
|---|---|
| 🔐 **Force Subscribe** | Users must join your channel before using the bot |
| 🚫 **Ban / Unban** | Time-based bans with a reason, plus a banned-users list |
| 📢 **Broadcast** | Send a message to every user (reply to any message) |
| 📊 **Stats & Logs** | Uptime, total users, premium users, CPU / RAM / disk, bot logs |
| 💎 **Premium Mode** | Premium users + upload-limit control (free limit configurable) |
| 🔄 **Remote Restart** | Restart the bot from Telegram |
| 🗃️ **Log Channel** | Optional channel for activity logs |

### 🌐 Web Dashboard
A stylish **Ultra Status** page served by the bot itself — live bot status, users, uptime, CPU, RAM, disk and network usage. See [Render Free setup and idle behavior](RENDER.md).

### ⚙️ Settings Panel
Everything in one inline menu with `/settings`: **Prefix · Suffix · Caption · Audio Language · Auto Post · Post Mode · Dump Channel** (admin) **· Post Channel** (admin) **· Export / Import Settings**.

### 📤 Export / Import Settings
Move your whole setup to another account in two steps.

| Step | What to do |
|---|---|
| 📤 **Export** | `/settings` → **Export Settings** (or `/export_settings`). The bot sends a `Goku_Settings_<id>.json` file |
| 📥 **Import** | On the other account, send that file to the bot — or use **Import Settings** / reply to the file with `/import_settings` |

- **Included:** prefix, suffix, caption, auto-rename format, thumbnail, output type, rename mode, audio language, auto post, post mode, watermark & size.
- **Dump channel** is included only for admin accounts.
- Import changes only the settings of the account that sends the file. Don't share the file with others.

---

## 🚀 Deploy Me

<details>
<summary>📌 <b>Deploy to Render</b></summary>

<br/>

Follow [Render Free setup](RENDER.md) to deploy your updated branch with the included Docker Blueprint. Free instances can sleep and lose pending jobs.

</details>

<details>
<summary>📌 <b>Deploy to Koyeb</b></summary>

<br/>

[![Deploy to Koyeb](https://www.koyeb.com/static/images/deploy/button.svg)](https://app.koyeb.com/deploy?type=git&repository=github.com/goku2203/Goku-Rename-Data&env[BOT_TOKEN]&env[API_ID]&env[API_HASH]&env[ADMIN]&env[DB_URL]&env[DB_NAME]=Goku-Rename-Bot&env[FORCE_SUB]&env[LOG_CHANNEL]&run_command=python%20bot.py&branch=main&name=goku-rename-bot)

</details>

<details>
<summary>📌 <b>Deploy to Heroku</b></summary>

<br/>

<a href="https://heroku.com/deploy?template=https://github.com/goku2203/Goku-Rename-Data">
  <img src="https://img.shields.io/badge/Deploy%20To%20Heroku-7952b3?style=for-the-badge&logo=heroku&logoColor=white" alt="Deploy to Heroku" height="38"/>
</a>

</details>

<details>
<summary>📌 <b>Deploy to Railway</b></summary>

<br/>

[![Deploy on Railway](https://railway.app/button.svg)](https://railway.app/new/template?template=https://github.com/goku2203/Goku-Rename-Data)

</details>

<details>
<summary>🐳 <b>Run with Docker / VPS</b></summary>

<br/>

```bash
git clone https://github.com/goku2203/Goku-Rename-Data
cd Goku-Rename-Data

# Docker
docker build -t goku-rename-bot .
docker run -d --env-file .env goku-rename-bot

# or plain Python (needs ffmpeg installed)
pip install -r requirements.txt
python3 bot.py
```

</details>

---

## 🔑 Required Configs

| Variable | Required | Description |
|---|:---:|---|
| `API_ID` | ✅ | From [my.telegram.org](https://my.telegram.org) |
| `API_HASH` | ✅ | From [my.telegram.org](https://my.telegram.org) |
| `BOT_TOKEN` | ✅ | Get it from [@BotFather](https://t.me/BotFather) |
| `ADMIN` | ✅ | Admin user ID(s), separated by a space |
| `DB_URL` | ✅ | MongoDB URL from [cloud.mongodb.com](https://cloud.mongodb.com) |
| `DB_NAME` | ➖ | Keep the existing database name when migrating. Default `Auto_Rename_Bot` |
| `FORCE_SUB` | ➖ | Optional channel username without `@`. Disabled if empty |
| `LOG_CHANNEL` | ➖ | Log channel ID (must start with `-100`) |
| `RKN_PIC` | ➖ | Image URL shown on `/start` |
| `PORT` | ➖ | Web server port (default `10000`) |
| `STRING_SESSION` | ➖ | Telegram **Premium** account string session — requires a private `LOG_CHANNEL` for staging large files |
| `POST_CHANNEL_ID` | ➖ | Optional backup for the Auto Post channel — normally you set it from the bot with `/post_channel` |

> 🎬 **Poster generator:** add your free [TMDB API key](https://www.themoviedb.org/settings/api) as the `TMDB_API_KEY` environment variable.

---

## 🤖 Bot Commands

<details>
<summary>👤 <b>User Commands</b></summary>

```text
start         - Check I am alive
settings      - Open the settings panel
mode          - Switch Auto / Manual rename
set_type      - Default output: Document or Video
autorename    - Set custom rename format
viewformat    - View your rename format
set_prefix    - Set a file name prefix
del_prefix    - Delete prefix
set_suffix    - Set a file name suffix
del_suffix    - Delete suffix
set_caption   - Set a custom caption
see_caption   - View your caption
del_caption   - Delete your caption
view_thumb    - View your thumbnail
del_thumb     - Delete your thumbnail
dump          - Set your dump channel
see_dump      - View your dump channel
del_dump      - Remove your dump channel
poster        - Generate a movie / series poster
set_watermark - Set your poster watermark
autopost      - Auto Post ON / OFF
postmode      - Every File / Once per Series
export_settings - Export all your settings as a file
import_settings - Import settings from an exported file
```

</details>

<details>
<summary>👑 <b>Admin Commands</b></summary>

```text
status        - Bot & server status
logs          - Get bot logs
restart       - Restart the bot
ban           - Ban a user
unban         - Unban a user
banned_users  - List banned users
broadcast     - Message all users (reply to a message)
post_channel  - Set / view the Auto Post channel
del_post_channel - Remove the Auto Post channel
```

</details>

---

## 🧩 How To Use

1. Send **any file** (or a **direct link**) to the bot.
2. In **Auto** mode it renames instantly. In **Manual** mode, reply with the new name.
3. Pick **Document / Video / Audio** (or let your default `/set_type` decide).
4. Your thumbnail, caption, prefix & suffix are applied — done! ✅
5. Want the same setup on another account? **Export Settings** → send the file there. 📤
6. With **Auto Post** ON, the matching poster post lands in your dump channel right before the file. 📢

---

## 🗂️ Project Structure

```text
Goku-Rename-Data/
├── bot.py                    # Entry point
├── config.py                 # Environment config
├── script.py                 # All bot texts
├── app.json                  # Heroku template
├── Dockerfile · Procfile     # Deployment files
├── helper/
│   ├── database.py           # MongoDB user settings
│   └── utils.py              # Progress bar, helpers
├── plugins/
│   ├── file_rename.py        # Core renamer + FFmpeg
│   ├── auto_rename.py        # Smart name parser
│   ├── url_uploader.py       # Direct link uploader
│   ├── post_forward.py       # Auto Post (title post → dump)
│   ├── poster.py             # TMDB poster generator
│   ├── thumbnail_designs.py  # 18 poster designs (fonts/ folder-la bundled Google Fonts use pannum)
│   ├── settings.py           # Settings panel
│   ├── settings_backup.py    # Export / Import settings
│   ├── thumb_and_cap.py      # Thumbnail & caption
│   ├── dump.py               # Dump channel
│   ├── force_sub.py          # Force subscribe
│   ├── admin_panel.py        # Admin tools
│   └── web_support.py        # Web dashboard server
└── templates/welcome.html    # Status page UI
```

---

## 📌 Note

- Fork the repo and edit it as you like. ⭐ A star is always appreciated!
- Please **keep the credits** — it is required by the license.
- Found a bug? Open an [issue](https://github.com/goku2203/Goku-Rename-Data/issues) or message on [Telegram](https://t.me/Goku_Stark).

## ❣️ Special Thanks

- 💖 **[Goku Stark](https://t.me/Goku_Stark)** — developer & maintainer of this version
- 🙏 **[Digital Botz](https://github.com/DigitalBotz)** & **[RknDeveloper](https://github.com/RknDeveloper)** — original base project, [Digital-Auto-Rename-Bot](https://github.com/DigitalBotz/Digital-Auto-Rename-Bot)
- 🙏 **[JayMahakal](https://github.com/JayMahakal98)** — contributions to the earlier base
- 🎬 **[TMDB](https://www.themoviedb.org)** — movie & series data and images

---

<div align="center">

### 🕒 Last Updated: `12-12-2026`

**Made with ❤️ by [Goku Stark](https://t.me/Goku_Stark)**

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:24243e,50:302b63,100:0f0c29&height=120&section=footer" width="100%"/>

</div>
