# Set up on your own computer (Windows, macOS, Linux)

> **Tested on:** Windows 10 and Debian Linux. **macOS is untested**: the macOS steps below are written from how Python and Playwright normally work on a Mac, not from a real run. If something differs on your Mac, please open an issue.

This guide takes you from nothing to a weekly automatic sync. You only copy and paste commands. No coding.

You need:
- An Apple Music subscription.
- The link to at least one **public** Spotify playlist.
- About 3 GB of free disk space, and a computer that can stay on for a few hours the first time.

This is an unofficial tool. It is not affiliated with Apple or Spotify. Use it for your own playlists.

**Time estimates (measured on one setup, yours will differ):**

| Run | Time |
|---|---|
| First import, 4 playlists (about 4,900 songs) | about 2 to 3 hours |
| First import, 1 playlist | about 40 to 60 minutes |
| Weekly run afterwards | about 10 to 15 minutes |

Running on an always-on server instead? See [SETUP-SERVER.md](SETUP-SERVER.md).

---

## Step 1. Install Python and Git

You need Python 3.10 or newer, and Git.

**Windows**
1. Go to https://www.python.org/downloads/ and install the newest Python 3. On the first screen, tick **Add python.exe to PATH**.
2. Go to https://git-scm.com/download/win and install Git (accept the defaults).
3. Open **PowerShell** (press the Windows key, type `PowerShell`, press Enter). Check both:

```powershell
python --version
```
You should see `Python 3.10` or higher.

```powershell
git --version
```
You should see a `git version` line.

**macOS**
1. Open **Terminal** (press Cmd+Space, type `Terminal`, press Enter).
2. Install Apple's command line tools (this includes Git). Click Install if a window pops up:

```bash
xcode-select --install
```
3. Install Python from https://www.python.org/downloads/ (the macOS installer), then check:

```bash
python3 --version
```
You should see `Python 3.10` or higher.

**Linux (Debian or Ubuntu)**

```bash
sudo apt update && sudo apt install -y python3 python3-venv python3-pip git libatomic1
```
```bash
python3 --version
```
You should see `Python 3.10` or higher. On other distributions, install the same packages with your package manager.

---

## Step 2. Download the project

macOS / Linux:
```bash
git clone https://github.com/WestbergLabs/flip-spotify-to-apple-music.git
```
Windows (PowerShell):
```powershell
git clone https://github.com/WestbergLabs/flip-spotify-to-apple-music.git
```
Use the real address of this repository in place of the one above (the green **Code** button on the GitHub page shows it).

Then go into the folder.

macOS / Linux:
```bash
cd flip-spotify-to-apple-music
```
Windows (PowerShell):
```powershell
cd flip-spotify-to-apple-music
```
You are now "inside" the project. **Every command below is run from this folder.** If you close the window, open a new one and run the `cd` command again.

---

## Step 3. Create a private Python environment and install the tools

This keeps the project's tools separate from the rest of your computer.

**macOS / Linux**
```bash
python3 -m venv .venv
```
```bash
source .venv/bin/activate
```
Your prompt now starts with `(.venv)`.

**Windows (PowerShell)**
```powershell
python -m venv .venv
```
```powershell
.\.venv\Scripts\Activate.ps1
```
Your prompt now starts with `(.venv)`.

If Windows says "running scripts is disabled", run this once, then repeat the activate command:
```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

Now install (same on all systems):
```bash
pip install -r requirements.txt
```
You should see `Successfully installed playwright ...`.

```bash
playwright install chromium
```
You should see a download progress bar for Chromium (a few minutes).

**Linux only:** a fresh Debian or Ubuntu install is missing libraries Chromium needs. Run this once (it needs `libatomic1` from the earlier apt line):
```bash
sudo .venv/bin/playwright install-deps chromium
```

Whenever you open a new window later, activate the environment again (the `source ...` or `.\.venv\...` line above) before running `python`.

---

## Step 4. Sign in to Apple Music (once)

```bash
python login.py
```

A browser window opens on Apple Music.
1. Sign in with your Apple ID and finish the two-factor code.
2. Wait. You have up to 10 minutes. The window closes by itself.

You should see `saved state.json`, and a new file `state.json` in the folder.

**Keep `state.json` private.** It is your Apple login, as sensitive as a password. Never email it, upload it, or put it on GitHub. (The project's `.gitignore` already blocks it.)

If it prints `not signed in`, you ran out of time. Run it again.

---

## Step 5. Choose your playlists

1. Copy the example file. (If you used `install.sh` or `install.ps1`, this is already done.)

macOS / Linux:
```bash
cp playlists.example.txt playlists.txt
```
Windows (PowerShell):
```powershell
copy playlists.example.txt playlists.txt
```
2. Open `playlists.txt` in any text editor (Notepad is fine).
3. Delete the sample lines and paste your own Spotify playlist links, one per line. In Spotify use Share, then Copy link to playlist. The playlists must be public. A link looks like this:

`https://open.spotify.com/playlist/4YMkH66qLTZGyir5R8ZCia?si=abc123`

Example with two playlists, the second with its own Apple name after a `|`:
```text
# my playlists
https://open.spotify.com/playlist/4YMkH66qLTZGyir5R8ZCia?si=abc123
https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M | My Custom Name
```
Lines starting with `#` and blank lines are ignored. Bare playlist IDs and `spotify:playlist:...` links also work. An older `playlists.json` still works if you already have one.
Rules:
- The playlist must be **public** on Spotify.
- The Apple playlist gets the Spotify playlist's name. Add `apple_name` only if you want a different name.
- Keep the commas and quotes exactly as shown. If you only have one playlist, delete the second line and the comma after the first.

---

## Step 6. Test with a few songs

This copies only the first 10 songs into a throwaway playlist called "Sync test".

```bash
python sync.py --limit 10 --name "Sync test" --only https://open.spotify.com/playlist/4YMkH66qLTZGyir5R8ZCia
```
Use one of your own playlist links after `--only`. (`--name` renames one playlist, so `--only` says which one.)

You should see lines like `Sync test: 10 on Spotify, 10 added | audit: ...`. Open the Music app or music.apple.com, go to Library, Playlists, and look for **Sync test**. Delete it by hand when you are done (the tool never deletes anything).

If something fails, see [TROUBLESHOOTING.md](TROUBLESHOOTING.md).

---

## Step 7. Run the full import

```bash
python sync.py
```
This is the long one: about 2 to 3 hours for 4 playlists (a measured estimate). Leave the computer on and awake. You can stop it with Ctrl+C at any time and run it again. Progress is saved as it goes, and it never adds the same song twice.

You should see progress lines like `... 25/1299 checked`, and at the end of each playlist an `audit:` line. How to read it: [USAGE.md](USAGE.md#how-to-read-the-audit-line).

---

## Step 8. Run it every Saturday at 2 AM

Your computer must be on (and not asleep) at that time.

### macOS / Linux (cron)

1. Find the full path of the project folder:
```bash
pwd
```
2. Open your schedule file:
```bash
crontab -e
```
(If it asks which editor, pick `nano`.)
3. Add this line at the bottom. Replace `/path/to/flip-spotify-to-apple-music` with the path from step 1:
```
0 2 * * 6 cd /path/to/flip-spotify-to-apple-music && .venv/bin/python sync.py >> sync.log 2>&1
```
4. Save (in nano: Ctrl+O, Enter, Ctrl+X).

What it means: minute 0, hour 2, any day of month, any month, day 6 (Saturday). Output goes to `sync.log` in the project folder.

On macOS (untested), if `sync.log` stays empty, cron may lack permission: System Settings, Privacy & Security, Full Disk Access, add `/usr/sbin/cron`.

### Windows (Task Scheduler)

Run these in PowerShell, **from the project folder**:
```powershell
$a = New-ScheduledTaskAction -Execute "$PWD\.venv\Scripts\python.exe" -Argument "sync.py" -WorkingDirectory "$PWD"
```
```powershell
$t = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Saturday -At 2am
```
```powershell
Register-ScheduledTask -TaskName "SpotifyAppleSync" -Action $a -Trigger $t
```
You should see a table with `SpotifyAppleSync` and State `Ready`.

Optional: if the computer was off at 2 AM, run the task as soon as it is next on:
```powershell
Set-ScheduledTask -TaskName "SpotifyAppleSync" -Settings (New-ScheduledTaskSettingsSet -StartWhenAvailable)
```

Test the task right now (this starts a real sync):
```powershell
Start-ScheduledTask -TaskName "SpotifyAppleSync"
```
Remove it later:
```powershell
Unregister-ScheduledTask -TaskName "SpotifyAppleSync" -Confirm:$false
```
Note: the Windows task shows no output window. To see what happened, run `python sync.py --audit-only` by hand afterwards.

---

## Later

- Apple asks you to sign in again about every 6 months. Repeat Step 4 when a run says `Apple session expired`.
- Add a playlist, read the audit, or use other options: [USAGE.md](USAGE.md).
- Something broke: [TROUBLESHOOTING.md](TROUBLESHOOTING.md).
