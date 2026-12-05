<h1 align="center">Flip Spotify to Apple Music: free playlist sync</h1>

<p align="center"><b>A free, open-source Spotify to Apple Music playlist converter with weekly auto-sync. No Spotify account, no Spotify API key, no $99 Apple Developer fee.</b></p>

<p align="center">Playlist transfer and migration, ISRC matching, a 1-for-1 audit of every song, runs locally or self-hosted in Docker (Playwright).</p>

Built for fans of the [The Real Hip-Hop](https://www.facebook.com/groups/1076753087344461) Facebook group playlists, but it works with **any public Spotify playlist**. Run it once for a full import, then weekly to pick up new songs.

<!-- screenshot: terminal showing the audit line -->

## Contents

[What it does](#what-it-does-and-does-not-do) · [Is this for me?](#is-this-for-me) · [Choose your path](#choose-your-path) · [Quick start](#quick-start-local-computer) · [How long](#how-long-does-it-take) · [How it finds songs](#how-it-finds-songs) · [The audit](#what-the-audit-tells-you) · [Cover art](#cover-art) · [Safety](#safety-notes) · [Docs](#more-help) · [License](#license)

## What it does and does not do

**Does**
- Reads the public Spotify playlist page (every song, not just the first 100).
- Finds each song on Apple Music and adds it to a playlist of the same name in your Apple Music library.
- Adds only. Re-runs never add the same song twice.
- Prints a 1-for-1 audit after every run that accounts for every song.
- Matched about 97% of 4,900 hip-hop songs. The rest are mostly not on Apple Music.

**Does not**
- Remove songs. Apple's API cannot do it (see the duplicates tip in [Troubleshooting](docs/TROUBLESHOOTING.md)).
- Set playlist cover art. Apple's API cannot do it; you set covers by hand ([how](#cover-art)).
- Work with private Spotify playlists.
- Find songs Apple Music does not have. They are listed for your review.

> **Tested on Windows 10 and Debian Linux** (a fresh install, and the Docker image: it builds, starts a browser and reads Spotify). **macOS is untested.** Python and Playwright run on macOS, so it should work, but the macOS steps in the guides are written, not verified. If you try it on a Mac, please open an issue and say what happened. The Apple sign-in itself needs a real account, so it was only tested on the author's own.

> **Not every song is on both platforms.** Spotify and Apple Music do not have the same catalog. Independent releases, mixtape tracks, songs with uncleared samples, and songs Apple lists but cannot stream in your country exist on one service only. Expect most of a typical playlist to match, and a few percent not to (about 3% for the hip-hop playlists this was built on). Nothing is dropped silently: every song that cannot be added is listed for you in the audit (see [What the audit tells you](#what-the-audit-tells-you)), so you can search for it by hand or accept the gap. Only songs from Apple's US store are used.

> **Unofficial.** It drives the Apple Music web player with your own signed-in session and reads Spotify's public page. It can break if either site changes, and it is not affiliated with Apple or Spotify.

## Is this for me?

**Yes, if** you pay for Apple Music, follow public Spotify playlists, and want them copied into your Apple library automatically.

**No, if** you only use Spotify, the playlist is private, or you need songs removed when they leave Spotify.

You need an Apple Music subscription, Python 3.10 or newer (local path), and a computer that is on at the scheduled time. No coding is required, just copy and paste the commands below.

## Choose your path

| | Local computer | Always-on server (Docker) |
|---|---|---|
| Best for | Trying it out, one person | Set it and forget it |
| Works on | Windows and Linux (tested); macOS (**untested**, see below) | Any Linux box with Docker |
| Weekly run | Computer must be awake | Runs by itself |
| Apple sign-in | On the same machine | Sign in on your computer, copy the session over |
| Guide | [docs/SETUP-LOCAL.md](docs/SETUP-LOCAL.md) | [docs/SETUP-SERVER.md](docs/SETUP-SERVER.md) |

Not sure? Start local. You can move to a server later.

## Quick start (local computer)

**1. Install** (needs Python 3.10+ and git)

macOS / Linux:
```bash
git clone https://github.com/WestbergLabs/flip-spotify-to-apple-music.git
cd flip-spotify-to-apple-music
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```
Windows (PowerShell):
```powershell
git clone https://github.com/WestbergLabs/flip-spotify-to-apple-music.git
cd flip-spotify-to-apple-music
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
playwright install chromium
```

**2. Sign in to Apple Music (one time).** A browser window opens; sign in, including 2FA. It saves `state.json` and closes itself.
```bash
python login.py
```

**3. Add your playlists.** Copy the example file, then paste your Spotify playlist links into it, one per line (Share, then Copy link to playlist).
```bash
cp playlists.example.txt playlists.txt
```
Windows: `copy playlists.example.txt playlists.txt`

**4. Test with a few songs** into a throwaway playlist.
```bash
python sync.py --limit 10 --name "Sync test" --only https://open.spotify.com/playlist/4YMkH66qLTZGyir5R8ZCia
```
Use one of your own links after `--only`.


**5. Run it for real, then schedule it.** The first full run takes hours (see below) and can be stopped and resumed. For the weekly schedule (cron on macOS/Linux, Task Scheduler on Windows) see [docs/SETUP-LOCAL.md](docs/SETUP-LOCAL.md).
```bash
python sync.py
```

## How long does it take?

> These are rough estimates from one real setup (4 playlists, about 4,900 songs). Yours will vary.

| Run | Estimate |
|---|---|
| First import | About 2 to 3 hours, one time. Safe to stop and restart; progress is saved. |
| Weekly run | About 10 to 15 minutes for a few dozen new songs |
| Big update week | About 20 to 30 minutes |

## How it finds songs

Apple's search is slow and rate-limited, so cheaper sources are asked first. Each result is cached, so a song is looked up only once.

1. **Deezer**, then **MusicBrainz**: free sources for a song's ISRC (a unique recording ID).
2. **Apple by ISRC**: fast batch lookups.
3. **Apple text search** (title and artist) for what is still unmatched.
4. **Last resorts**, at most every 4 weeks per song: cleaned-title search, iTunes search, [Odesli](https://odesli.co), and browsing the artist's Apple catalog.

## What the audit tells you

After each playlist, one line shows where every unique Spotify song landed:

```
The Real Hip Hop: 2020's: 1299 on Spotify, 0 added | audit: 1299 unique = IN 1245 + UNAVAILABLE 0 + PENDING 54 + MISSING 0; extra 0, dups 0
```

| Bucket | Meaning |
|---|---|
| **IN** | In your Apple playlist |
| **PENDING** | No Apple match found; waiting for your review |
| **UNAVAILABLE** | You reviewed it and accepted it is not on Apple Music |
| **MISSING** | Unexpected. Take a look |

The buckets always add up to the Spotify total. Details, the review files and the `--audit-only` check are in [docs/USAGE.md](docs/USAGE.md).

## Cover art

Apple's API cannot set playlist covers, so if you want one, set it by hand once per playlist with any image you like.

- **Mac:** open the playlist in Music, click the cover, choose the image.
- **iPhone:** open the playlist, tap the ••• button, choose Edit, tap the cover, choose the image.

## Safety notes

> **`state.json` is your Apple login session. Treat it like a password.** Never commit it, post it or share it.

- Apple asks you to sign in again roughly every 6 months. When a run says `Apple session expired`, run `python login.py` again.
- This is for personal use with your own account and your own library.
- The script only adds songs; it never deletes anything from your library.

## More help

| Guide | What is in it |
|---|---|
| [docs/SETUP-LOCAL.md](docs/SETUP-LOCAL.md) | Detailed setup and scheduling on your own computer |
| [docs/SETUP-SERVER.md](docs/SETUP-SERVER.md) | Docker setup, copying your session, failure alerts |
| [docs/USAGE.md](docs/USAGE.md) | Command-line options, audit files, the review workflow |
| [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | Error messages and fixes |

## License

MIT. See [LICENSE](LICENSE). This project is not affiliated with Apple or Spotify.
