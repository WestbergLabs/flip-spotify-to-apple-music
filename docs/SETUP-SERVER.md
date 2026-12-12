# Set up on an always-on server

Use this if you have a small Linux server or home server that stays on (a mini PC, a Raspberry Pi class machine, a VPS, a Proxmox container).

The catch: a server has no screen, and Apple sign-in needs a browser window. So you **sign in on your own computer once, then copy the login file to the server**.

Estimates (measured on one setup, yours will differ): first import of 4 playlists (about 4,900 songs) about 2 to 3 hours; weekly run about 10 to 15 minutes.

---

## Part 1. On your own computer: get state.json

Follow Steps 1 to 4 of [SETUP-LOCAL.md](SETUP-LOCAL.md). Stop after Step 4 (do not schedule anything there). You now have a file called `state.json` in the project folder.

`state.json` is your Apple login. Treat it like a password. Only copy it to a server you control.

---

## Part 2. On the server (Docker, recommended)

You need Docker with the Compose plugin. Check:
```bash
docker compose version
```
You should see a version number. If not, install Docker from https://docs.docker.com/engine/install/.

1. Download the project and make the data folder (use this repository's real address):
```bash
git clone https://github.com/WestbergLabs/flip-spotify-to-apple-music.git
```
```bash
cd flip-spotify-to-apple-music
```
```bash
mkdir -p data
```

2. **From your own computer**, in the project folder, copy the login file to the server. Replace `youruser` and `your-server` with yours (works in PowerShell and bash):
```bash
scp state.json youruser@your-server:~/flip-spotify-to-apple-music/data/
```
You should see the file name and `100%`.

3. Back **on the server**, lock the file down:
```bash
chmod 600 data/state.json
```

4. Create your playlist list inside `data/` (see [SETUP-LOCAL.md, Step 5](SETUP-LOCAL.md#step-5-choose-your-playlists) for how to find the ID):
```bash
cp playlists.example.txt data/playlists.txt
```
```bash
nano data/playlists.txt
```
Save with Ctrl+O, Enter, Ctrl+X.

Everything the tool creates (cache, audit files, your login) lives in `data/`. That folder is the only thing worth backing up.

5. Build the image (a few minutes, once):
```bash
docker compose build
```
You should end with a line saying the image was built.

6. Test with 10 songs into a throwaway playlist. Use your own playlist ID with `--only` if you have several, because `--name` puts every playlist into the same one:
```bash
docker compose run --rm sync python sync.py --limit 10 --name "Sync test" --only https://open.spotify.com/playlist/4YMkH66qLTZGyir5R8ZCia
```
You should see `Sync test: 10 on Spotify, ...` and the playlist should appear in your Music app. Delete it by hand afterwards.

7. Full import. It takes hours. This keeps running after you close your SSH window:
```bash
nohup docker compose run --rm -T sync > data/first-run.log 2>&1 &
```
Watch it (Ctrl+C stops watching, not the job):
```bash
tail -f data/first-run.log
```
It is safe to stop and rerun: progress is saved.

---

## Part 3. Schedule it (Saturdays 2 AM)

Find the project path:
```bash
pwd
```
Open your schedule:
```bash
crontab -e
```
Add this line (use your path). The time is the server's clock; check it with `date`:
```
0 2 * * 6 cd /path/to/flip-spotify-to-apple-music && docker compose run --rm -T sync >> sync.log 2>&1
```

---

## No Docker? Plain Linux instead

1. On the server, follow Steps 1 to 3 of [SETUP-LOCAL.md](SETUP-LOCAL.md) (Linux parts), including `playwright install chromium` and the `install-deps` line.
2. From your computer, copy the login file into the **project folder** (not `data/`):
```bash
scp state.json youruser@your-server:~/flip-spotify-to-apple-music/
```
3. Skip `python login.py`. Create `playlists.txt` (Step 5) and test (Step 6).
4. Add the cron line from Step 8 of SETUP-LOCAL.md.

---

## Know when something goes wrong (optional)

You do not need any monitoring tool. Every run leaves a one-line summary in `last_run.txt` (in the project folder, or `data/` with Docker), for example `2026-12-12 02:14 UP: added 12`. A crash makes the command exit with an error, which cron, systemd and Task Scheduler can all notice. If you want a message on your phone or in a dashboard, pick one:

**Phone alerts with ntfy (free).** Install the ntfy app, subscribe to a topic name only you know, then set `NOTIFY_URL`:
```bash
NOTIFY_URL="https://ntfy.sh/your-secret-topic-name" docker compose run --rm -T sync
```
You get a message when a run crashes (for example `Apple session expired`) or when a song is unexpectedly missing. Any service that accepts a plain-text HTTP POST works the same way. With Docker you can also put `NOTIFY_URL=...` in the `.env` file (see `.env.example`).

**Uptime Kuma (only if you already run it).** Add a monitor of type **Push**, copy its push URL (it contains a secret token), and set `KUMA_PUSH="http://YOUR-KUMA-HOST/api/push/YOUR-TOKEN"` the same way. Set the monitor's interval to about 8 days so a run that never happens also alerts you.

What a run reports:
- **UP** when the run finishes. If some songs could not be matched, the message says so (for example "3 songs not found on Apple Music"), but that is a note and not an alarm.
- **DOWN** if the run crashes, with a short error message.
- **DOWN** after a full run only if a song is MISSING, which should never happen (see [USAGE.md](USAGE.md#songs-not-found-on-apple-music)). Songs not found on Apple Music never trigger DOWN. Test runs with `--limit`, `--name` or `--no-search` do not report this.

Without Docker, put the variable in front of `.venv/bin/python sync.py` in the cron line.

---

## Renew the Apple login (about every 6 months)

When a run says `Apple session expired: rerun login.py` (or your alert, or `last_run.txt`, shows that message):
1. On your own computer, in the project folder, activate the environment and run:
```bash
python login.py
```
2. Sign in again. It writes a fresh `state.json`.
3. Copy it over the old one on the server:
```bash
scp state.json youruser@your-server:~/flip-spotify-to-apple-music/data/
```
4. To check right away:
```bash
docker compose run --rm sync python sync.py --audit-only
```
You should see one `Apple has ... entries` line per playlist, with no error.
