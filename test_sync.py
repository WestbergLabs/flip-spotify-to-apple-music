"""Quick self-check, no network and no Apple login needed:  python test_sync.py"""
import os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.argv = ["sync.py"]
sys.path.insert(0, HERE)
import sync

def expect_exit(fn, text):
    try: fn()
    except SystemExit as e: assert text in str(e.code), (text, e.code); return
    raise AssertionError(f"expected exit mentioning {text!r}")

# --- playlist links in every accepted form
ID = "4YMkH66qLTZGyir5R8ZCia"
assert sync.spotify_id(f"https://open.spotify.com/playlist/{ID}?si=abc&pi=x") == ID
assert sync.spotify_id(f"spotify:playlist:{ID}") == ID
assert sync.spotify_id(f" {ID} ") == ID
assert sync.spotify_id("https://open.spotify.com/album/" + ID) is None
assert sync.spotify_id("hello") is None

# --- playlists.txt / playlists.json
with tempfile.TemporaryDirectory() as d:
    sync.DATA = d
    expect_exit(sync.read_playlists, "No playlist list found")
    open(os.path.join(d, "playlists.txt"), "w").write("# my lists\n\n")
    expect_exit(sync.read_playlists, "empty")
    open(os.path.join(d, "playlists.txt"), "w").write(f"https://open.spotify.com/playlist/{ID}?si=1 | My Name  # note\nspotify:playlist:{ID}\n")
    assert sync.read_playlists() == [{"spotify_id": ID, "apple_name": "My Name"}, {"spotify_id": ID}]
    open(os.path.join(d, "playlists.txt"), "w").write("not a link\n")
    expect_exit(sync.read_playlists, "line 1")
    os.remove(os.path.join(d, "playlists.txt"))
    open(os.path.join(d, "playlists.json"), "w").write("[{oops")
    expect_exit(sync.read_playlists, "not valid JSON")
    open(os.path.join(d, "playlists.json"), "w").write(f'[{{"spotify_id": "{ID}"}}]')
    assert sync.read_playlists() == [{"spotify_id": ID}]

# --- saving never leaves a half-written file
with tempfile.TemporaryDirectory() as d:
    p = os.path.join(d, "x.json"); sync.save(p, {"é": 1}); assert sync.load(p, None) == {"é": 1} and not os.path.exists(p + ".tmp")

# --- the run summary is always written, even with no monitoring tool configured
with tempfile.TemporaryDirectory() as d:
    sync.DATA = d; os.environ.pop("KUMA_PUSH", None); os.environ.pop("NOTIFY_URL", None)
    sync.notify("up", "added 3"); assert "UP: added 3" in open(os.path.join(d, "last_run.txt")).read()

# --- matching
ok, aok = sync.title_ok, sync.artist_ok
assert aok(["Run–D.M.C.", "EPMD"], "Run-DMC")
assert ok("Long Story Short ft. Heem", "Long Story Short (feat. Heem)")
assert ok("Steel Magnolia (featuring Barron Ricks)", "Steel Magnolia (featuring Barron Ricks) [LP Version]")
assert ok("The Wonder Years - Prod. by Hi Tek", "The Wonder Years")
assert ok("Killa Hill Niggas", "Killa Hill N*ggas")
assert ok('"Ahead of Its Time" Produced By M-Phazes', "Ahead of Its Time")
assert not aok(["Reks"], "Revellers") and not ok("Say Goodnight", "The Wonder Years")

# --- command line: typos and bad values stop instead of starting a full sync
def cli(*a): return subprocess.run([sys.executable, os.path.join(HERE, "sync.py"), *a], capture_output=True, text=True, env={**os.environ, "DATA_DIR": tempfile.gettempdir()})
r = cli("--help"); assert r.returncode == 0 and "--audit-only" in r.stdout
r = cli("--limt", "3"); assert r.returncode != 0 and "Unknown option" in r.stderr
r = cli("--limit"); assert r.returncode != 0 and "needs a value" in r.stderr
r = cli("--limit", "abc"); assert r.returncode != 0 and "whole number" in r.stderr

# --- --status needs no network or login and says what it knows
with tempfile.TemporaryDirectory() as d:
    open(os.path.join(d, "last_run.txt"), "w").write("2026-12-12 02:14 UP: added 12" + chr(10))
    r = subprocess.run([sys.executable, os.path.join(HERE, "sync.py"), "--status"], capture_output=True, text=True, env={**os.environ, "DATA_DIR": d})
    assert r.returncode == 0 and "UP: added 12" in r.stdout, (r.stdout, r.stderr)

# --- stop syncing a playlist: its records go, the others stay
with tempfile.TemporaryDirectory() as d:
    sync.DATA = d; A, B = "4YMkH66qLTZGyir5R8ZCia", "4jTPa7sstcbdqyRWmpksVD"
    open(os.path.join(d, "playlists.txt"), "w").write(f"https://open.spotify.com/playlist/{A}" + chr(10))
    sync.save(sync.AUDIT, {A: {"name": "A list", "IN": 1, "UNAVAILABLE": 0, "total": 2, "PENDING": 1, "MISSING": 0, "MISSING_list": [], "PENDING_list": [], "extra": [], "dups": 0, "collisions": 0},
                           B: {"name": "Gone list", "IN": 1, "UNAVAILABLE": 0, "total": 1, "PENDING": 0, "MISSING": 0, "MISSING_list": [], "PENDING_list": [], "extra": [], "dups": 0, "collisions": 0}})
    sync.save(sync.UNAV, {"x|y": {"title": "x", "artists": ["y"], "playlist": "Gone list", "uri": "spotify:track:1", "reviewed": False}})
    sync.forget(B)
    assert B not in sync.load(sync.AUDIT, {}) and A in sync.load(sync.AUDIT, {}) and sync.load(sync.UNAV, {}) == {}

print("all checks passed")
