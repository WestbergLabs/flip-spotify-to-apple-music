# One-time: sign in to Apple Music in a visible browser; saves your session to state.json
# Run on a computer with a screen (not inside Docker). Copy state.json into data/ for Docker.
import os
from playwright.sync_api import sync_playwright
DATA = os.environ.get("DATA_DIR", os.path.dirname(os.path.abspath(__file__)))
os.makedirs(DATA, exist_ok=True)
print("A browser window will open. Sign in to Apple Music (including any 2FA code). You have 10 minutes.")
with sync_playwright() as p:
    b = p.chromium.launch(headless=False)
    c = b.new_context(viewport={"width": 1300, "height": 900})
    pg = c.new_page(); pg.goto("https://music.apple.com/us/new")
    for _ in range(600):  # up to 10 min for you to sign in (incl. 2FA)
        if any(k["name"] == "media-user-token" for k in c.cookies()): break
        pg.wait_for_timeout(1000)
    else: raise SystemExit("Not signed in after 10 minutes. Run login.py again.")
    pg.wait_for_timeout(3000)
    c.storage_state(path=os.path.join(DATA, "state.json"))
    print("Saved state.json in", DATA, "- keep it private, it is your Apple login.")
