# Troubleshooting

Find the message you see in the left column. Run commands from the project folder with the environment active. With Docker, put `docker compose run --rm sync` in front of `python ...` commands.

| What you see | What it means | Fix |
|---|---|---|
| `Apple session expired: rerun login.py` | Your Apple login (`state.json`) is old. Normal about every 6 months | Run `python login.py` and sign in again. On a server, copy the new `state.json` into `data/` (see [SETUP-SERVER.md](SETUP-SERVER.md#renew-the-apple-login-about-every-6-months)) |
| `not signed in` (from `login.py`) | You did not finish signing in within 10 minutes | Run `python login.py` again and finish sign-in and the 2FA code faster |
| `FileNotFoundError` mentioning `state.json` | No login file yet | Run `python login.py` (server: copy `state.json` into `data/`) |
| `No playlist list found` | No playlist list yet | Copy `playlists.example.txt` to `playlists.txt` and put your Spotify links in it (Docker: `data/playlists.txt`) |
| `playlists.txt line N: no Spotify playlist id found` | That line is not a Spotify playlist link | Paste the link from Spotify's Share menu, one per line. Album and artist links do not work |
| `0 tracks scraped`, or a playlist shows `0 on Spotify` | The playlist is private, the ID is wrong, or Spotify changed its page | Open the link in a private browser window. If it asks you to log in, make it public. Check the ID has no `?si=...` part. If it still fails, open an issue on GitHub |
| `scrape short (N vs M last time), rescrolling once` | Spotify's page loaded fewer songs than last time, so the tool scrolled again | Normal. Nothing to do |
| `rate limited, waiting 60s` (then 120s, 240s, 480s) | Apple is throttling search | Wait. The tool retries. If it gives up (`Apple rate limit (429); rerun later, progress is saved`), rerun in an hour, or run `python sync.py --no-search` to do only the fast ISRC matching |
| `AssertionError: (500, ...)` when adding songs | Apple's server failed on that request | Try again later. If a very large playlist keeps failing, delete the playlist in the Music app and run again |
| `AssertionError: (401, ...)` or `(403, ...)` | Apple rejected the login | Same as session expired: run `python login.py` again |
| `Apple silently ignored N adds (not streamable in the US store)` | Apple refused some songs (metadata-only or not playable). | Normal. The tool treats them as unmatched and they appear in the review list |
| Songs missing from the Apple playlist | Not every song exists on Apple Music, or none of the sources found it | Open `audit.txt` and `unavailable_review.csv`. Search the song on Apple Music; if you find it, add it by hand. Then see [USAGE.md](USAGE.md#the-review-workflow) |
| Songs still missing after you improved something or updated the project | The tool remembers failed lookups for 4 weeks | Run `python sync.py --retry-all` (slow) |
| Duplicates in a playlist (`dups` is above 0 in the audit line) | Apple's API cannot remove songs | Delete that playlist in the Music app, then run `python sync.py`. It rebuilds the playlist clean from `cache.json` in a few minutes |
| `extra N` in the audit line | Songs in your Apple playlist that are not (or no longer) on Spotify | Normal. The tool never deletes songs. Remove them by hand if you want |
| Playlist has the wrong name or an extra "Sync test" | `--name` was used in a test | Delete the test playlist by hand in the Music app |
| Every playlist ended up in one playlist | You ran with `--name` and several playlists | Delete that playlist in the Music app and rerun without `--name` |
| `python` or `playwright` is not recognized (Windows) | Python is not on PATH, or the environment is not active | Run `.\.venv\Scripts\Activate.ps1` first. If `python` is still not found, reinstall Python and tick **Add python.exe to PATH** |
| `running scripts is disabled on this system` (Windows) | PowerShell blocks the activate script | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, then activate again |
| `playwright: command not found` (macOS/Linux) | Environment not active | Run `source .venv/bin/activate` |
| `Executable doesn't exist at ...` or `Looks like Playwright was just installed` | The browser was not downloaded, or Playwright was updated | Run `playwright install chromium` |
| `Host system is missing dependencies to run browsers`, or `error while loading shared libraries` (`libnss3`, `libglib-2.0`, `libatomic.so.1`) on Linux | A fresh Linux install lacks libraries Chromium and Playwright need | Run `sudo apt install -y libatomic1`, then `sudo .venv/bin/playwright install-deps chromium`. In Docker, run `docker compose build --no-cache` |
| `login.py` fails with `Missing X server or $DISPLAY` (Linux or server) | There is no screen to show the browser | Run `login.py` on your own computer instead and copy `state.json` over |
| Nothing happens on schedule | The computer was asleep, or the schedule line is wrong | Check `sync.log` (cron). Check the path in the cron line. On Windows, Task Scheduler, find `SpotifyAppleSync` and look at Last Run Result |
| `last_run.txt` or your alert says DOWN | The run crashed, or a song is unexpectedly MISSING | The message says which. "N songs need review" on an UP line is only a note: do the [review workflow](USAGE.md#the-review-workflow) when you like |

## Still stuck?

Run a read-only check and look at its output:
```bash
python sync.py --audit-only
```
If you open a GitHub issue, include the message you saw. **Do not post `state.json`, any alert URL (ntfy topic or Kuma token), or your `data/` folder.**
