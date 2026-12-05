# Spotify playlist(s) -> Apple Music library playlist(s). Additive: adds new tracks only.
# Usage: python sync.py [--limit N] [--name "X" --only ID] [--only ID] [--no-search] [--audit-only] [--retry-all] [--confirm-unavailable] [--status] [--list] [--forget ID] [--help]
# Config: playlists.txt (one Spotify link per line) or playlists.json, in the project folder (Docker: /data)
import csv, difflib, json, os, re, sys, time, unicodedata, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from playwright.sync_api import sync_playwright
from spotify import tracks as spotify_tracks

DIR = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_DIR", DIR)      # config + login + cache live here (Docker: /data)
CACHE = os.path.join(DATA, "cache.json")      # spotify uri-ish key -> apple catalog id (or null = no match)
API = "https://amp-api.music.apple.com/v1"
for _s in (sys.stdout, sys.stderr):   # song titles are not ASCII; Windows consoles default to a legacy codepage
    try: _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception: pass
USAGE = """Usage: python sync.py [options]

  (no options)           sync every playlist in playlists.txt / playlists.json
  --limit N              only the first N songs of each playlist (testing)
  --only ID_OR_LINK      only that one playlist from your list
  --name "X"             name the Apple playlist X (use together with --only)
  --no-search            skip Apple text search and last-resort sources (if Apple is rate-limiting you)
  --audit-only           read-only check of Spotify against your Apple playlists; changes nothing
  --status               instant summary of the last run (no network, no login needed)
  --list                 the playlists in your list, with the names they got
  --forget ID_OR_LINK    clean up the records of a playlist you removed from your list (the Apple playlist itself stays)
  --retry-all            ignore the "already tried within 4 weeks" memory
  --confirm-unavailable  mark everything on the review list as reviewed (after reading unavailable_review.csv)
  -h, --help             this text"""
args = sys.argv[1:]
_FLAGS = {"--limit": 1, "--name": 1, "--only": 1, "--no-search": 0, "--retry-all": 0, "--audit-only": 0, "--status": 0, "--list": 0, "--forget": 1, "--confirm-unavailable": 0, "--help": 0, "-h": 0}
if "-h" in args or "--help" in args: print(USAGE); sys.exit(0)
_i = 0
while _i < len(args):   # reject typos: a misspelled flag must not silently start a full sync
    if args[_i] not in _FLAGS: sys.exit(f"Unknown option {args[_i]!r}.\n\n{USAGE}")
    if _FLAGS[args[_i]] and (_i + 1 >= len(args) or args[_i + 1].startswith("-")): sys.exit(f"{args[_i]} needs a value.\n\n{USAGE}")
    _i += 1 + _FLAGS[args[_i]]
try: LIMIT = int(args[args.index("--limit") + 1]) if "--limit" in args else None
except ValueError: sys.exit("--limit needs a whole number, for example --limit 10")
NOSEARCH = "--no-search" in args   # ISRC matches only; skip the slow Apple text search (use while rate-limited)
NAME = args[args.index("--name") + 1] if "--name" in args else None
RETRY = "--retry-all" in args   # ignore the 4-week "already tried" gates (use after improving matching)
AUDIT_ONLY = "--audit-only" in args   # read-only: compare each playlist with Spotify, change nothing

def norm(s):
    s = re.sub(r"\(feat[^)]*\)|\[feat[^\]]*\]|\bfeat\.?.*$|- *(\d{4} )?remaster(ed)?.*$|\(.*?remaster.*?\)", "", s.lower())
    return re.sub(r"[^a-z0-9]+", " ", s).strip()

JS = """async ([method,url,body,h])=>{
  const r=await fetch(url,{method,headers:{Authorization:h.authorization,'media-user-token':h['media-user-token'],'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});
  let j=null;try{j=await r.json()}catch(e){}
  return [r.status,j]}"""

MBDONE = os.path.join(DATA, "mb_done.json")   # tracks already asked of MusicBrainz (do not repeat)
ISRCS = os.path.join(DATA, "isrc.json")     # track key -> ISRC ("" = Deezer had no match)

def _get(u):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=15) as r: return json.load(r)
        except Exception: time.sleep(1 + i)

def deezer_isrcs(t):
    """Up to 3 distinct ISRCs for (title, artists) from Deezer's free public API (no login).
    One song often has several ISRCs (one per release); Apple may only know one of them, so we try all."""
    name, artists = t[:2]; a = artists[0] if artists else ""; out = []; failed = False
    for q in (f"{a} {name}", f"{a} {norm(name)}"):
        r = _get("https://api.deezer.com/search?limit=8&q=" + urllib.parse.quote(q)); failed = failed or r is None
        for c in (r or {}).get("data", []):
            ca = norm(c["artist"]["name"])
            if (norm(a) in ca or ca in norm(a)) and difflib.SequenceMatcher(None, norm(c["title"]), norm(name)).ratio() >= 0.85:
                d = _get(f"https://api.deezer.com/track/{c['id']}") or {}
                if d.get("isrc") and d["isrc"] not in out: out.append(d["isrc"])
                if len(out) >= 3: return out
        if out: break
    return out or (None if failed else out)   # None = lookup failed (retry next run), [] = really no ISRC

def mb_isrcs(t):
    """Source 2: MusicBrainz (free, ~1 request/sec). Up to 3 ISRCs from recordings whose title+artist match."""
    name, artists = t[:2]; a = artists[0] if artists else ""; out = []
    q = f'recording:"{name.replace(chr(34), "")}" AND artist:"{a.replace(chr(34), "")}"'
    for i in range(4):
        try:
            req = urllib.request.Request("https://musicbrainz.org/ws/2/recording?fmt=json&limit=5&query=" + urllib.parse.quote(q),
                                         headers={"User-Agent": "flip-spotify-to-apple-music/0.1 (https://github.com/WestbergLabs/flip-spotify-to-apple-music)"})
            d = json.load(urllib.request.urlopen(req, timeout=20)); break
        except Exception: time.sleep(3 * (i + 1))
    else: return None   # failed: do not remember as 'no ISRC'
    for r in d.get("recordings", []):
        names = norm(" ".join(x["name"] for x in r.get("artist-credit", []) if isinstance(x, dict) and "name" in x))
        if difflib.SequenceMatcher(None, norm(r["title"]), norm(name)).ratio() >= 0.85 and norm(a) in names:
            out += [x for x in r.get("isrcs", []) if x not in out]
    return out[:3]

def isrc_list(v):  # isrc.json values: old format was a single string
    return [v] if isinstance(v, str) and v else (v if isinstance(v, list) else [])

PACE = 1.5   # seconds between Apple searches (Apple rate-limits fast bursts with HTTP 429)
class RateLimited(Exception): pass

AUDIT = os.path.join(DATA, "audit.json"); UNAV = os.path.join(DATA, "unavailable.json")
TRIED = os.path.join(DATA, "tried.json"); COUNTS = os.path.join(DATA, "counts.json")
def load(p, d):
    if not os.path.exists(p): return d
    try:
        with open(p, encoding="utf8") as f: return json.load(f)
    except ValueError: sys.exit(f"{p} is damaged (probably an interrupted write). Delete it and run again; that song memory is rebuilt, but the first run will be slow.")
def save(p, o):   # write to a temp file, then swap: a Ctrl+C mid-write can no longer corrupt the real file
    with open(p + ".tmp", "w", encoding="utf8") as f: json.dump(o, f, indent=0, ensure_ascii=False)
    os.replace(p + ".tmp", p)

def check(st, j, ok=(200, 201, 204)):
    if st in ok: return
    if st in (401, 403): sys.exit(f"Apple rejected the request (HTTP {st}): your login has probably expired. Run python login.py again.")
    raise AssertionError((st, j))

def notify(status, msg):
    """Say how the run went. Always writes last_run.txt. Optional extras (set as environment variables):
    NOTIFY_URL = an ntfy.sh-style topic URL (gets a plain-text POST when something needs attention), KUMA_PUSH = Uptime Kuma push URL."""
    try:
        with open(os.path.join(DATA, "last_run.txt"), "w", encoding="utf8") as f: f.write(f"{time.strftime('%Y-%m-%d %H:%M')} {status.upper()}: {msg}\n")
    except OSError: pass
    k, n = os.environ.get("KUMA_PUSH"), os.environ.get("NOTIFY_URL")
    try:   # a failing alert must never break a finished run
        if k: urllib.request.urlopen(f"{k}{'&' if '?' in k else '?'}status={status}&msg=" + urllib.parse.quote(msg[:100]), timeout=15)
        if n and status == "down": urllib.request.urlopen(urllib.request.Request(n, data=msg.encode("utf8"), headers={"Title": "Spotify to Apple Music sync"}), timeout=15)
    except Exception as e: print(f"  (alert failed: {e})", flush=True)

def spotify_id(s):   # accepts a full link, a spotify:playlist: URI, or the bare 22-character id
    m = re.search(r"playlist[/:]([A-Za-z0-9]{22})", s or "") or re.fullmatch(r"\s*([A-Za-z0-9]{22})\s*", s or "")
    return m.group(1) if m else None

def read_playlists():
    """playlists.txt (one Spotify link per line, optional '| Apple name', # comments) or playlists.json."""
    txt, js = os.path.join(DATA, "playlists.txt"), os.path.join(DATA, "playlists.json"); cfg = []
    if os.path.exists(txt):
        with open(txt, encoding="utf8") as f: lines = f.read().splitlines()
        for n, line in enumerate(lines, 1):
            line = line.split("#", 1)[0].strip()
            if not line: continue
            link, _, nm = line.partition("|"); pid = spotify_id(link)
            if not pid: sys.exit(f"playlists.txt line {n}: no Spotify playlist id found in {link.strip()!r}")
            cfg.append({"spotify_id": pid, **({"apple_name": nm.strip()} if nm.strip() else {})})
    elif os.path.exists(js):
        try:
            with open(js, encoding="utf8") as f: raw = json.load(f)
        except ValueError as e: sys.exit(f"playlists.json is not valid JSON ({e}). Compare it with playlists.example.json")
        for x in raw if isinstance(raw, list) else []:
            pid = spotify_id(x.get("spotify_id", "")) if isinstance(x, dict) else None
            if not pid: sys.exit(f"playlists.json: this entry has no usable spotify_id: {x!r}")
            cfg.append({**x, "spotify_id": pid})
    else: sys.exit(f"No playlist list found. Create {txt} with one Spotify playlist link per line (see playlists.example.txt).")
    if not cfg: sys.exit("Your playlist list is empty. Add at least one public Spotify playlist link.")
    return cfg
def key_of(name, artists): return norm(name) + "|" + norm(artists[0] if artists else "")

def clean(s):   # looser than norm(): only for comparing, never for cache keys
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().replace("&", " and ")
    s = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", s)                    # (feat. X) [LP Version] (Remix) ...
    s = re.sub(r"\bprod(uced)?\.? by\b.*$", "", s)                    # "Title" Produced By X (no dash or brackets)
    s = re.sub(r" - .*$", "", s)                                      # - Prod. by X, - 30 Years Remaster, - Nyte Time Mix
    return norm(re.sub(r"\b(ft|feat|featuring)\b\.?.*$", "", s))      # "ft. Heem"
def title_ok(spot, apple):
    a, b = clean(spot), clean(apple)
    if a == b or difflib.SequenceMatcher(None, a, b).ratio() >= 0.85: return True
    return "*" in apple and bool(re.fullmatch(re.escape(apple.lower()).replace(r"\*", ".{1,3}"), spot.lower()))   # censored N*ggas
def sq(s): return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower())
def artist_ok(artists, apple_artist):   # any listed artist is part of Apple's artist string (Run-D.M.C. == Run-DMC, A & B credits)
    n, q = norm(apple_artist), sq(apple_artist)
    return any((norm(x) and norm(x) in n) or (len(sq(x)) >= 4 and sq(x) in q) for x in artists)

def fetch_have(api, pid):
    """Everything in the Apple library playlist: [{id (catalogId or None), name, artist}]."""
    items, url = [], f"/me/library/playlists/{pid}/tracks?limit=100"
    while url:
        st, j = api("GET", url)
        if st == 404: break           # empty new playlist
        check(st, j, (200,))
        for x in j["data"]:
            a = x["attributes"]; items.append({"id": (a.get("playParams") or {}).get("catalogId"), "name": a.get("name", ""), "artist": a.get("artistName", "")})
        url = j.get("next")
    return items
def index_items(items):
    byname = {}
    for i in items: byname.setdefault(norm(i["name"]), []).append(norm(i["artist"]))
    return {i["id"] for i in items if i["id"]}, byname
def in_playlist(t, artists, byname):   # same song already there (any Apple version / uploaded file) -> don't add a duplicate
    return any(norm(x) and any(norm(x) in ar for ar in byname.get(norm(t), [])) for x in artists)

def rescue(api, t, artists, uri, deep=False):
    """Last-resort sources for a song every normal path missed. Returns an Apple catalog id or None."""
    def exists(cid):
        st, j = api("GET", f"/catalog/us/songs?ids={cid}"); return st == 200 and bool((j or {}).get("data")) and bool(j["data"][0]["attributes"].get("playParams"))
    a0 = artists[0] if artists else ""
    st, j = api("GET", f"/catalog/us/search?types=songs&limit=10&term={urllib.parse.quote(clean(t) + ' ' + a0)}"); time.sleep(PACE)   # 0) Apple again, cleaned title (no feat/remix/prod tags)
    for s_ in (((j or {}).get("results", {}).get("songs", {}) or {}).get("data", []) if st == 200 else []):
        if s_["attributes"].get("playParams") and title_ok(t, s_["attributes"]["name"]) and artist_ok(artists, s_["attributes"]["artistName"]): return s_["id"]
    d = _get("https://itunes.apple.com/search?entity=song&limit=10&country=US&term=" + urllib.parse.quote(f"{t} {a0}")); time.sleep(3)   # 1) iTunes search (separate limit from Apple Music's)
    for r in (d or {}).get("results", []):
        if title_ok(t, r.get("trackName", "")) and artist_ok(artists, r.get("artistName", "")) and exists(r["trackId"]): return str(r["trackId"])
    if deep: d = None   # Odesli already answered for this song on an earlier run
    else: d = _get("https://api.song.link/v1-alpha.1/links?userCountry=US&url=" + urllib.parse.quote("https://open.spotify.com/track/" + (uri or "").split(":")[-1])); time.sleep(7)   # 2) Odesli (~10/min)
    eid = (((d or {}).get("linksByPlatform") or {}).get("appleMusic") or {}).get("entityUniqueId", "")
    if eid.startswith("ITUNES_SONG::") and exists(eid.split("::")[1]): return eid.split("::")[1]
    st, j = api("GET", f"/catalog/us/search?types=songs&limit=25&term={urllib.parse.quote(t)}"); time.sleep(PACE)   # 3) Apple, title only, wider net
    for s in (((j or {}).get("results", {}).get("songs", {}) or {}).get("data", []) if st == 200 else []):
        if s["attributes"].get("playParams") and title_ok(t, s["attributes"]["name"]) and artist_ok(artists, s["attributes"]["artistName"]): return s["id"]

def artist_tracks(api, artist, acache):
    """Every song Apple's US catalog has for an artist: [[name, id], ...]. Slow (a few requests per album batch) so it is cached in artist_cache.json."""
    k = norm(artist)
    if k in acache: return acache[k]
    out = []
    st, j = api("GET", f"/catalog/us/search?types=artists&limit=5&term={urllib.parse.quote(artist)}"); time.sleep(PACE)
    ar = next((x for x in ((j or {}).get("results", {}).get("artists", {}) or {}).get("data", []) if norm(x["attributes"]["name"]) == k), None) if st == 200 else None
    if ar:
        ids, url = [], f"/catalog/us/artists/{ar['id']}/albums?limit=100"
        while url:
            st, j = api("GET", url); time.sleep(PACE)
            if st != 200: break
            ids += [x["id"] for x in j.get("data", [])]; url = j.get("next")
        for i in range(0, len(ids), 20):
            st, j = api("GET", f"/catalog/us/albums?include=tracks&ids={','.join(ids[i:i+20])}"); time.sleep(PACE)
            for al in (j or {}).get("data", []) if st == 200 else []:
                out += [[x["attributes"]["name"], x["id"]] for x in al.get("relationships", {}).get("tracks", {}).get("data", []) if x.get("type") == "songs" and x["attributes"].get("playParams")]
    acache[k] = out; save(os.path.join(DATA, "artist_cache.json"), acache)
    return out

def audit(tr, items, cache, unav):
    """1-for-1 check: every unique Spotify track is IN the Apple playlist, UNAVAILABLE (reviewed), PENDING review, or MISSING."""
    ids, byname = index_items(items); res = {"IN": 0, "UNAVAILABLE": 0, "PENDING": 0, "MISSING": 0, "MISSING_list": [], "PENDING_list": []}
    seen = {}
    for t, a, uri in tr:
        if uri in seen: continue
        k = seen[uri] = key_of(t, a); u = unav.get(k)
        line = f"{t} - {', '.join(a)}  https://open.spotify.com/track/{(uri or '').split(':')[-1]}"
        if (cache.get(k) and cache[k] in ids) or in_playlist(t, a, byname): st = "IN"
        elif u and u.get("reviewed"): st = "UNAVAILABLE"
        elif u: st = "PENDING"
        else: st = "MISSING"
        res[st] += 1
        if st in ("MISSING", "PENDING"): res[st + "_list"].append(line)
    want_ids = {cache.get(k) for k in seen.values()}; names = {norm(t) for t, _, _ in tr}
    res["extra"] = [f"{i['name']} - {i['artist']}" for i in items if i["id"] not in want_ids and norm(i["name"]) not in names]
    res["dups"] = len([i for i in items if i["id"]]) - len({i["id"] for i in items if i["id"]})
    grp = {}
    for t, a, uri in tr:
        if uri in seen: grp.setdefault(seen[uri], {})[uri] = f"{t} - {', '.join(a)}"
    res["collisions"] = len(seen) - len(set(seen.values())); res["total"] = len(seen)
    res["collision_list"] = [" | ".join(v.values()) for v in grp.values() if len(v) > 1]   # different Spotify entries that reduce to the same title+artist (e.g. original + remaster): one Apple song covers both
    return res

def write_reports(aud, unav):
    L = []
    for a in aud.values():
        L.append(f"== {a['name']}: {a['total']} unique Spotify tracks = IN {a['IN']} + UNAVAILABLE {a['UNAVAILABLE']} + PENDING {a['PENDING']} + MISSING {a['MISSING']}   (extra in Apple {len(a['extra'])}, duplicates {a['dups']}, key collisions {a['collisions']})")
        L += [f"  MISSING: {x}" for x in a["MISSING_list"]] + [f"  PENDING: {x}" for x in a["PENDING_list"]] + [f"  EXTRA (in Apple, not on Spotify): {x}" for x in a["extra"]] + [f"  SAME SONG TWICE ON SPOTIFY (one Apple entry covers both): {x}" for x in a.get("collision_list", [])]
    open(os.path.join(DATA, "audit.txt"), "w", encoding="utf8").write("\n".join(L) + "\n")
    with open(os.path.join(DATA, "unavailable_review.csv"), "w", encoding="utf8", newline="") as f:
        w = csv.writer(f); w.writerow(["reviewed", "title", "artists", "playlist", "spotify_link", "apple_search_link"])
        for v in unav.values():
            w.writerow([v.get("reviewed", False), v["title"], ", ".join(v["artists"]), v["playlist"], "https://open.spotify.com/track/" + v["uri"].split(":")[-1],
                        "https://music.apple.com/us/search?term=" + urllib.parse.quote(v["title"] + " " + " ".join(v["artists"][:1]))])

def run():
    if not os.path.exists(os.path.join(DATA, "state.json")): sys.exit(f"No Apple login found ({os.path.join(DATA, 'state.json')}). Run python login.py first.")
    cfg = read_playlists()
    if "--only" in args:   # one playlist
        want = args[args.index("--only") + 1]; want = spotify_id(want) or want
        cfg = [pl for pl in cfg if pl["spotify_id"] == want]
        if not cfg: sys.exit(f"--only {want}: that playlist is not in your playlist list.")
    if NAME and len(cfg) > 1: sys.exit('--name renames ONE playlist; add --only <link or id> so it is clear which.')
    cache = load(CACHE, {})
    counts = load(COUNTS, {})
    def scrape(pid):   # Spotify's list is virtualized and can drop rows: compare with the song count the page itself shows
        title, tr, total = spotify_tracks(pid)
        want = total or counts.get(pid, 0)   # no count on the page: fall back to last time's
        if want and len(tr) < (want if total else 0.97 * want):
            print(f"  scrape short ({len(tr)} of {want}), rescrolling once", flush=True)
            t2, tr2, _ = spotify_tracks(pid); tr = list({x[2]: x for x in tr + tr2}.values()); title = title or t2
            if want and len(tr) < 0.99 * want: sys.exit(f"Spotify only showed {len(tr)} of {want} songs for {pid}. Nothing was changed; run again in a few minutes.")
        if not tr: sys.exit(f"No songs found for Spotify playlist {pid}. Is it public, and is the link right?")
        counts[pid] = len(tr); save(COUNTS, counts); return title, tr
    lists, failed = {}, []   # id -> (title, tracks); scraped before Apple's playwright (no nesting)
    for pl in list(cfg):     # one unreadable playlist must not stop the others
        try: lists[pl["spotify_id"]] = scrape(pl["spotify_id"])
        except SystemExit as e:
            print(f"  skipping {pl['spotify_id']}: {e.code}", flush=True); failed.append(f"{pl['spotify_id']}: {e.code}"); cfg.remove(pl)
    if not cfg: sys.exit("; ".join(failed))
    if not cache: print("First run: this can take hours for big playlists. It is safe to stop (Ctrl+C) and run again; progress is saved.", flush=True)
    # Phase 1 (fast, no Apple): ISRCs from Deezer for every track we have no Apple match for yet
    isrcs = load(ISRCS, {})
    mb_done = set(load(MBDONE, []))
    todo = {}
    for title, tr in lists.values():
        for t in (tr[:LIMIT] if LIMIT else tr):
            k = norm(t[0]) + "|" + norm(t[1][0] if t[1] else "")
            if not cache.get(k) and not isinstance(isrcs.get(k), list): todo[k] = t   # old single-ISRC entries get re-queried for more candidates
    if todo and not AUDIT_ONLY:
        print(f"Looking up ISRCs on Deezer for {len(todo)} tracks...", flush=True)
        with ThreadPoolExecutor(5) as ex: found = list(ex.map(deezer_isrcs, todo.values()))
        isrcs.update({k: v for k, v in zip(todo, found) if v is not None})
        save(ISRCS, isrcs)
        print(f"  {sum(1 for v in found if v)}/{len(todo)} got an ISRC", flush=True)
    # Phase 1b: second source (MusicBrainz) for tracks Deezer couldn't give an ISRC for
    todo2 = {k: t for title, tr in lists.values() for t in (tr[:LIMIT] if LIMIT else tr)
             for k in [norm(t[0]) + "|" + norm(t[1][0] if t[1] else "")]
             if not cache.get(k) and not isrc_list(isrcs.get(k)) and k not in mb_done}
    if todo2 and not AUDIT_ONLY:
        print(f"Asking MusicBrainz for {len(todo2)} tracks Deezer missed (about {len(todo2) * 1.5 / 60:.0f} min)...", flush=True)
        for n, (k, t) in enumerate(todo2.items(), 1):
            r = mb_isrcs(t); time.sleep(1.5)
            if r is not None: isrcs[k] = r; mb_done.add(k)
            if n % 50 == 0:
                print(f"  musicbrainz {n}/{len(todo2)}", flush=True)
                save(ISRCS, isrcs); save(MBDONE, sorted(mb_done))
        save(ISRCS, isrcs); save(MBDONE, sorted(mb_done))
        print(f"  {sum(1 for k in todo2 if isrc_list(isrcs.get(k)))}/{len(todo2)} got an ISRC", flush=True)
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        c = b.new_context(storage_state=os.path.join(DATA, "state.json"))
        pg = c.new_page(); H = {}
        pg.on("request", lambda r: H.update(r.headers) if "amp-api" in r.url and "authorization" in r.headers else None)
        pg.goto("https://music.apple.com/us/library/playlists")
        for _ in range(30):
            if "media-user-token" in H: break
            pg.wait_for_timeout(1000)
        if "media-user-token" not in H: raise SystemExit("Apple session expired (or Apple is slow to answer): run python login.py again, then retry.")
        def api(m, path, body=None):
            for i in range(4):   # on 429 wait 1, 2, 4 min then give up; cache is saved so the next run resumes
                st, j = pg.evaluate(JS, [m, API + (path[3:] if path.startswith("/v1/") else path) if path.startswith("/") else path, body, H])
                if st != 429: return st, j
                print(f"  rate limited, waiting {60 * 2 ** i}s", flush=True); time.sleep(60 * 2 ** i)
            save(CACHE, cache); raise RateLimited("Apple rate limit (429); rerun later, progress is saved")
        added_total = 0; bad_total = 0; missing_total = 0; full = not (LIMIT or NAME or NOSEARCH)
        unav = load(UNAV, {}); tried = load(TRIED, {}); aud = load(AUDIT, {})
        for pl in cfg:
            title, tr = lists[pl["spotify_id"]]
            if LIMIT: tr = tr[:LIMIT]
            name = NAME or pl.get("apple_name") or title
            # find or create the library playlist
            pid, url = None, "/me/library/playlists?limit=100"
            while url and not pid:
                st, j = api("GET", url); check(st, j, (200,))
                pid = next((x["id"] for x in j["data"] if x["attributes"].get("name") == name), None)
                url = j.get("next")
            if not pid:
                st, j = api("POST", "/me/library/playlists", {"attributes": {"name": name}}); check(st, j, (200, 201))
                pid = j["data"][0]["id"]
            items = fetch_have(api, pid); have, byname = index_items(items)   # catalog ids already in it
            if AUDIT_ONLY:
                res = audit(tr, items, cache, unav); ids_ = [i["id"] for i in items if i["id"]]
                print(f"{name}: Apple has {len(items)} entries ({len(set(ids_))} distinct songs, {len(ids_) - len(set(ids_))} duplicate entries); Spotify {res['total']} unique | IN {res['IN']} + PENDING {res['PENDING']} + MISSING {res['MISSING']}; extra {len(res['extra'])}", flush=True)
                continue
            # Phase 2: look up ISRCs on Apple in batches (a few requests instead of one search per song)
            keyed = [(key_of(t, a), t, a) for t, a, _ in tr]
            need = sorted({x for k, _, _ in keyed if not cache.get(k) for x in isrc_list(isrcs.get(k))})
            by_isrc = {}
            for i in range(0, len(need), 10):
                url = f"/catalog/us/songs?filter[isrc]={','.join(need[i:i+10])}&limit=25"
                while url:
                    st, j = api("GET", url)
                    if st != 200: break
                    for sg in j.get("data", []):
                        if sg["attributes"].get("playParams"): by_isrc.setdefault(sg["attributes"].get("isrc"), sg["id"])   # playable only
                    url = j.get("next"); time.sleep(0.5)
                time.sleep(0.5)
            for k, _, _ in keyed:
                if not cache.get(k):
                    cache[k] = next((by_isrc[x] for x in isrc_list(isrcs.get(k)) if x in by_isrc), None)
            print(f"  {name}: {sum(1 for k, _, _ in keyed if cache.get(k))}/{len(keyed)} matched via ISRC/cache; text-searching the rest", flush=True)
            save(CACHE, cache)
            new = []; newkey = {}
            for n, (t, artists, uri) in enumerate(tr, 1):
                if n % 25 == 0:
                    print(f"  {name}: {n}/{len(tr)} checked", flush=True); save(CACHE, cache)
                key = key_of(t, artists)
                if not cache.get(key) and not NOSEARCH:  # retry misses each run
                    st, j = api("GET", f"/catalog/us/search?types=songs&limit=8&term={urllib.request.quote(t + ' ' + (artists[0] if artists else ''))}")
                    songs = ((j or {}).get("results", {}).get("songs", {}) or {}).get("data", []) if st == 200 else []
                    songs = [x for x in songs if x["attributes"].get("playParams")]   # playable only
                    best = None
                    for s_ in songs:   # any listed artist; exact title first, then the looser title compare (censored titles, Prod. tags, accents)
                        a_ = s_["attributes"]
                        if norm(a_["name"]) == norm(t) and artist_ok(artists, a_["artistName"]): best = s_["id"]; break
                    if not best:
                        for s_ in songs:
                            a_ = s_["attributes"]
                            if artist_ok(artists, a_["artistName"]) and title_ok(t, a_["name"]): best = s_["id"]; break
                    time.sleep(PACE)
                    if not best and (RETRY or time.time() - tried.get(key, 0) > 28 * 86400):   # extra sources, at most once every 4 weeks per song
                        best = rescue(api, t, artists, uri, deep=RETRY); tried[key] = time.time(); save(TRIED, tried)
                    cache[key] = best
                if cache.get(key) and cache[key] not in have and cache[key] not in new and not in_playlist(t, artists, byname):
                    new.append(cache[key]); newkey[cache[key]] = key
            if not NOSEARCH:   # last pass: browse each leftover artist's whole catalog (cached; at most every 4 weeks per song)
                acache = load(os.path.join(DATA, "artist_cache.json"), {}); left = {}
                for t, a, uri in tr:
                    k = key_of(t, a)
                    if a and not cache.get(k) and not in_playlist(t, a, byname) and (RETRY or time.time() - tried.get("artist:" + k, 0) > 28 * 86400): left.setdefault(a[0], []).append((t, a, k))
                if left: print(f"  {name}: browsing the Apple catalog of {len(left)} artists for {sum(map(len, left.values()))} leftover songs", flush=True)
                for a0, songs_ in left.items():
                    cat = artist_tracks(api, a0, acache)
                    for t, a, k in songs_:
                        hit = next((cid for nm, cid in cat if title_ok(t, nm)), None)
                        if hit: cache[k] = hit
                        tried["artist:" + k] = time.time()
                        if hit and hit not in have and hit not in new and not in_playlist(t, a, byname): new.append(hit); newkey[hit] = k
                save(TRIED, tried); save(CACHE, cache)
            bad = []; post = f"/me/library/playlists/{pid}/tracks"
            for i in range(0, len(new), 50):
                chunk = new[i:i+50]
                st, j = api("POST", post, {"data": [{"id": x, "type": "songs"} for x in chunk]})
                if st >= 500:   # Apple fails the WHOLE batch if one song is bad: retry one by one and set the bad ones aside
                    for x in chunk:
                        st, j = api("POST", post, {"data": [{"id": x, "type": "songs"}]}); time.sleep(0.3)
                        if st >= 500: bad.append(x)
                        else: check(st, j)
                else: check(st, j)
                time.sleep(0.5)
            for x in bad: cache[newkey[x]] = None   # treated as unmatched (shows up for review)
            if bad: print(f"  {name}: Apple refused {len(bad)} songs (error 500); treating them as unmatched", flush=True)
            new = [x for x in new if x not in bad]
            added_total += len(new); save(CACHE, cache)
            if new:
                for attempt in range(6):   # Apple can take a few seconds to show newly added songs, so wait before deciding any were ignored
                    items = fetch_have(api, pid); got = {i["id"] for i in items if i["id"]}
                    dropped = [x for x in new if x not in got and not in_playlist(*next(((t, a) for t, a, _ in tr if key_of(t, a) == newkey[x]), ("", [])), index_items(items)[1])]
                    if not dropped: break
                    if attempt < 5: time.sleep(8)
                for x in dropped: cache[newkey[x]] = None   # Apple ignored the add (song not streamable here): treat as unmatched
                if dropped: print(f"  {name}: Apple silently ignored {len(dropped)} adds (not streamable in the US store); treating them as unmatched", flush=True); save(CACHE, cache)
            if full:   # keep the reviewed "not on Apple Music" list in step with Spotify and the cache
                cur = {key_of(t, a) for t, a, _ in tr}
                for k in [k for k, u in unav.items() if u["playlist"] == name and (k not in cur or cache.get(k))]: del unav[k]
                _, byname = index_items(items)
                for t, a, uri in tr:
                    k = key_of(t, a)
                    if not cache.get(k) and k not in unav and not in_playlist(t, a, byname):
                        unav[k] = {"title": t, "artists": a, "playlist": name, "uri": uri, "reviewed": False}
                save(UNAV, unav)
            res = audit(tr, items, cache, unav); aud[pl["spotify_id"]] = dict(res, name=name); save(AUDIT, aud)
            bad_total += res["MISSING"] + res["PENDING"]; missing_total += res["MISSING"]
            print(f"{name}: {len(tr)} on Spotify, {len(new)} added | audit: {res['total']} unique = IN {res['IN']} + UNAVAILABLE {res['UNAVAILABLE']} + PENDING {res['PENDING']} + MISSING {res['MISSING']}; extra {len(res['extra'])}, dups {res['dups']}", flush=True)
        if not AUDIT_ONLY: write_reports(aud, unav)
        b.close()
    # DOWN only for a crash or an unexpected MISSING song; songs merely waiting for your review are a note, not an alarm
    notify("down" if ((missing_total and full) or failed) else "up", f"added {added_total}" + (f", {bad_total} songs need review" if bad_total else "") + ("; COULD NOT READ: " + "; ".join(failed) if failed else ""))

def show_status():
    """What the last run did, from files already on disk (no network, no login)."""
    p = os.path.join(DATA, "last_run.txt")
    print(open(p, encoding="utf8").read().strip() if os.path.exists(p) else "No run recorded yet.")
    known = load(AUDIT, {})
    try: ids = [c["spotify_id"] for c in read_playlists()]
    except SystemExit: ids = list(known)
    for i in ids:   # only playlists still in your list (a removed one is not shown)
        a = known.get(i)
        print(f"{a['name']}: {a['IN']} of {a['total']} songs in Apple Music, {a['PENDING'] + a['MISSING']} not matched" if a else f"{i}: in your list, waiting for its first sync")

def show_list():
    known = load(AUDIT, {})
    for c in read_playlists(): print(c["spotify_id"], known.get(c["spotify_id"], {}).get("name", "(not synced yet)"))

def forget(pid):
    """After you take a playlist out of your list: drop its status and review-list records. The Apple playlist stays (Apple's API cannot delete it)."""
    pid = spotify_id(pid) or pid
    aud = load(AUDIT, {}); a = aud.pop(pid, None); name = a["name"] if a else None; save(AUDIT, aud)
    counts = load(COUNTS, {}); counts.pop(pid, None); save(COUNTS, counts)
    unav = load(UNAV, {}); gone = [k for k, u in unav.items() if name and u.get("playlist") == name]
    for k in gone: del unav[k]
    save(UNAV, unav); write_reports(aud, unav)
    print(f"Forgot {name or pid}: removed its status entry and {len(gone)} songs from the review list. The playlist in Apple Music stays; delete it there if you want it gone.")

if __name__ == "__main__":
    if "--status" in args: show_status(); sys.exit(0)
    if "--list" in args: show_list(); sys.exit(0)
    if "--forget" in args: forget(args[args.index("--forget") + 1]); sys.exit(0)
    if "--confirm-unavailable" in args:   # after reading unavailable_review.csv: accept everything still unmatched as truly not on Apple Music
        u = load(UNAV, {}); n = 0
        for v in u.values():
            if not v.get("reviewed"): v["reviewed"] = True; v["reviewed_on"] = time.strftime("%Y-%m-%d"); n += 1
        save(UNAV, u); print(f"marked {n} songs as reviewed-unavailable"); sys.exit()
    try: run()
    except BaseException as e:
        if not isinstance(e, SystemExit) or e.code not in (None, 0): notify("down", str(e.code if isinstance(e, SystemExit) else e))
        raise
