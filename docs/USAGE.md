# Using the tool

Run every command from the project folder, with the Python environment active (see [SETUP-LOCAL.md](SETUP-LOCAL.md)). With Docker, put `docker compose run --rm sync` in front of the command instead, for example `docker compose run --rm sync python sync.py --audit-only`.

## Options

| Option | What it does | Use it when |
|---|---|---|
| (none) | Full sync of every playlist in `playlists.txt` | The first import and the weekly run |
| `--limit N` | Only the first N songs of each playlist | Testing |
| `--name "X"` | Put songs in an Apple playlist called "X" | Testing. **All** playlists in your file go into that one playlist, so combine with `--only` |
| `--only LINK_OR_ID` | Only that one playlist from your list (paste its link or ID) | Testing, or syncing a single playlist |
| `--no-search` | Skip Apple text search and the last-resort sources. Only ISRC matches | Apple is rate limiting you (429) |
| `--audit-only` | Read-only check of Spotify against Apple. Changes nothing | You want a fresh, full check |
| `--status` | Instant summary of the last run from files on disk (no network, no login) | You just want to see how the last run went |
| `--list` | The playlists in your list and the names they got | You want to see what you are syncing |
| `--forget LINK_OR_ID` | Clears the status and review-list records of a playlist you removed from `playlists.txt` | After you stop syncing a playlist. The Apple playlist stays; delete it in the Music app |
| `--retry-all` | Ignore the "already tried in the last 4 weeks" memory and retry every unmatched song with every source | After you update the project, or when you think songs should match now. Slow |
| `--confirm-unavailable` | Mark every song on the review list as reviewed | You finished the review workflow below |

Examples:
```bash
python sync.py --only 4YMkH66qLTZGyir5R8ZCia
```
```bash
python sync.py --audit-only
```
```bash
python sync.py --confirm-unavailable
```
`--limit`, `--name` and `--no-search` count as test runs: they do not update the review list and they never send a "down" alert for missing songs.

`--audit-only` still opens Spotify's page and your Apple session, so it needs `state.json`, but it adds nothing.

The tool only ever **adds** songs. It never deletes anything from your Apple playlists.

## What the weekly run does

1. Reads each public Spotify playlist page (all songs, not just the first 100).
2. Finds songs it has not matched yet, trying the cheapest source first: Deezer ISRC, MusicBrainz ISRC, Apple ISRC lookup, Apple text search, then last-resort sources (at most once every 4 weeks per song).
3. Adds new songs to the Apple playlist of the same name (it creates the playlist if needed).
4. Prints a 1-for-1 audit line per playlist and writes `audit.txt` and `unavailable_review.csv`.

How long (measured estimates, yours will differ):
- Weekly run, 4 playlists: about 10 to 15 minutes.
- First import, 4 playlists (about 4,900 songs): about 2 to 3 hours.
- First import, one playlist: about 40 to 60 minutes.

You can stop with Ctrl+C and rerun. Progress is saved every 25 songs.

## How to read the audit line

After each playlist you see one line like this:

```
The Real Hip Hop: 2020's: 1299 on Spotify, 0 added | audit: 1299 unique = IN 1245 + UNAVAILABLE 0 + PENDING 54 + MISSING 0; extra 0, dups 0
```

- `1299 on Spotify`: songs found on the Spotify page.
- `0 added`: songs added to Apple this run.
- The four buckets add up to the unique Spotify total. Every song is in exactly one:

| Bucket | Meaning | What you do |
|---|---|---|
| IN | The song is in your Apple playlist | Nothing |
| PENDING | No Apple match found by any method; waiting for you to look | Do the review workflow |
| UNAVAILABLE | You reviewed it and accepted it is not on Apple Music | Nothing |
| MISSING | Unexpected: not matched and not on the review list | Look at `audit.txt`; run again |

- `extra`: songs in the Apple playlist that are not on Spotify (maybe removed from Spotify). The tool never deletes them.
- `dups`: the same Apple song appears twice. See [TROUBLESHOOTING.md](TROUBLESHOOTING.md).

Why some songs never match: some songs are genuinely not on Apple Music (Spotify-only or independent releases). Apple also lists some songs as "metadata only" (visible but not playable). The tool ignores those and never adds them.

## The files it writes

In the project folder (or `data/` with Docker):

- `audit.txt`: for each playlist, the totals, then every PENDING and MISSING song with a Spotify link, plus EXTRA songs and songs that appear twice on Spotify.
- `unavailable_review.csv`: the songs still unmatched. Columns: `reviewed`, `title`, `artists`, `playlist`, `spotify_link`, `apple_search_link`. Open it in Excel or any spreadsheet.
- `cache.json` and others: the tool's memory. Safe to delete, but the next run is slow again.

## The review workflow

1. Run a full sync (`python sync.py`).
2. Open `unavailable_review.csv`.
3. Click the `apple_search_link` for a few songs. If you find a playable version on Apple Music, add it to the playlist by hand in the Music app.
4. When you are happy with the rest, tell the tool:
```bash
python sync.py --confirm-unavailable
```
You should see `marked N songs as reviewed-unavailable`.

From then on those songs count as UNAVAILABLE. New songs that cannot be matched show up as PENDING again, so nothing is dropped silently. Each unmatched song is retried against the slower sources every 4 weeks, and it leaves the list on its own if it starts matching.

## Add a playlist

1. Copy the Spotify playlist's link (Share, then Copy link to playlist). It must be public.
2. Open `playlists.txt` (with Docker: `data/playlists.txt`) and paste the link on a new line. Add `| My Name` after it if you want your own Apple playlist name:
```text
https://open.spotify.com/playlist/YOUR_NEW_PLAYLIST | Optional custom name
```
3. Import only the new one first:
```bash
python sync.py --only YOUR_NEW_ID
```
The weekly run picks it up from then on.

## Set cover art

Apple's web API cannot set playlist covers or remove songs. Set a cover by hand in the Music app, using any image you like.
