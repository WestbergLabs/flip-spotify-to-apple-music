# Full public-playlist track list: scroll the web page, capture the GraphQL responses (no login)
import json, re, sys
from playwright.sync_api import sync_playwright

VIEW_H = 1800   # tall window: more rows per screen
STEP = 1200     # scroll less than one window height at a time, or the virtualized list skips rows and they never load

def tracks(pid):
    """Returns (playlist name, [(title, [artists], spotify uri), ...], total shown on the page or None)."""
    seen = {}
    def on_resp(r):
        if "pathfinder" in r.url and r.request.method in ("POST", "GET"):
            try: d = r.json()
            except Exception: return
            def walk(o):
                if isinstance(o, dict):
                    if o.get("__typename") == "Track" and o.get("name"):
                        a = [x["profile"]["name"] for x in o.get("artists", {}).get("items", []) if x.get("profile")]
                        seen[o.get("uri")] = (o["name"], a, o.get("uri"))
                    for v in o.values(): walk(v)
                elif isinstance(o, list):
                    for v in o: walk(v)
            walk(d)
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        pg = b.new_page(viewport={"width": 1400, "height": VIEW_H})
        pg.on("response", on_resp)
        pg.goto(f"https://open.spotify.com/playlist/{pid}"); pg.wait_for_timeout(5000)
        m = re.search(r"([\d,]{2,})\s+songs?\b", pg.inner_text("body"))   # the header says e.g. "1,158 songs, 71 hr"
        total = int(m.group(1).replace(",", "")) if m else None
        last = -1; stale = 0
        while stale < 25 and not (total and len(seen) >= total):   # stop once we have them all, or nothing new loads for a while
            pg.mouse.move(700, 500); pg.mouse.wheel(0, STEP); pg.wait_for_timeout(700)
            stale = stale + 1 if len(seen) == last else 0; last = len(seen)
        title = re.sub(r" *[-|] *(playlist by.*|Spotify.*)$", "", pg.title()).strip()
        b.close()
    return title, list(seen.values()), total

if __name__ == "__main__":
    n, t, total = tracks(sys.argv[1]); print(n, len(t), "of", total)
