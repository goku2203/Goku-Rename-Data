# Goku Rename Bot on Render Free

## Apply the update

Use either the complete ZIP or the patch. The patch was prepared against
`goku2203/Goku-Rename-Data` at `56469e6caf3269bd9b08ab48cf32a3b7082b8f50`.
On a clean checkout, put the patch one directory above the repository and run
the following from the repository root.

```sh
git apply --check ../Goku-Render-Free.patch
git apply ../Goku-Render-Free.patch
```

For the ZIP, extract it and use the folder containing `render.yaml` and
`Dockerfile` as the repository root. Keep the hidden ignore files. Review your
changes and put that version in the Git branch you intend to connect to Render.
Using the original unchanged branch will deploy the old code.

## Deploy one instance

1. Open **Render Dashboard → New → Blueprint**. Connect the updated repository,
   select the branch with the fixes and use the root `render.yaml`.
2. Confirm the proposed service is **Web Service**, **Docker**, **Free**.
   Run only one instance with this bot token.
3. Supply the five required values below through Render. Keep secrets out of
   Git, screenshots, logs and the Docker build context.
4. Under **Environment**, add any optional values you use. When migrating,
   preserve the existing `DB_NAME` so users keep their settings. Allow the
   service's outbound addresses in MongoDB Atlas and give the database user
   read/write access to that database.
5. Deploy. Render provides `PORT`. The app listens on `0.0.0.0`. The image
   includes Python 3.11, FFmpeg, FFprobe and fonts. Leave build and start
   overrides empty. The health check at `/health` responds with 503 during
   startup and 200 once the bot starts. The public dashboard is at `/`.

| Variable | Value |
|---|---|
| `API_ID` and `API_HASH` | Numeric Telegram API ID and matching hash from my.telegram.org |
| `BOT_TOKEN` | BotFather token |
| `ADMIN` | Numeric Telegram user IDs separated by spaces |
| `DB_URL` | MongoDB connection string, including credentials |
| `DB_NAME` | Optional, defaults to `Auto_Rename_Bot` |
| `FORCE_SUB` | Optional channel username. For a private channel ID, ensure the bot can read its invite link. Admins skip membership checks |
| `LOG_CHANNEL` | Optional private channel ID. New user logs are disabled when empty |
| `STRING_SESSION` | Optional Premium session. Requires `LOG_CHANNEL`. Both accounts must have access. The bot must be able to copy and delete staged files |
| `TMDB_API_KEY` | Optional, required for poster searches |
| `POST_CHANNEL_ID` | Optional backup for the admin's `/post_channel` setting |
| `RKN_PIC` | Optional welcome image URL. Empty selects text only |

## Free instance limits

[Render Free web services](https://render.com/docs/free) can spin down after
15 minutes without inbound traffic. Telegram uses an outbound connection and a
chat message alone cannot wake a sleeping instance. Open the service URL and
wait for `/health` to return 200 before sending a file. Automatic self-pings
are disabled. Use the Render dashboard for actual usage. The bot's hours
counter is only an estimate.

Settings and the post index persist in MongoDB. The queue, temporary files
and local logs can disappear on restart or spin-down. Long transfers can
be interrupted. The queue processes one file at a time, with up to 24 jobs
including the active transfer. There are 32 dispatcher workers so controls
such as cancellation can still run while jobs wait.

Normal and Premium transfer caps are 2000 and 4000 MiB respectively. Actual
capacity depends on Telegram and available disk. Downloads reserve 64 MiB of
disk headroom. Metadata rewriting needs space for another copy. If that fails
or space is too low, the bot keeps the downloaded bytes. Generated posters are
limited to 1920 pixels on the longest side to reduce peak memory use.

## Verify

Run `python -m unittest discover -s tests -v` after installing
`requirements.txt` and FFmpeg. The suite uses local samples and stand-ins for
Telegram, TMDB and MongoDB. After deployment, check `/start`, `/settings` and
`/set_type` with a small document and a short video. Verify a public direct
link, cancel one queued job, then check the destination before enabling a dump
channel or a Premium session.

Only rename bot plugins listed in `bot.py` load. The nine unrelated FileStore
modules are retained for reference. They require a separate configuration and
database API. Avoid enabling automatic discovery of every Python file.
