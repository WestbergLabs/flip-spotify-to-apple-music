#!/usr/bin/env bash
# One-step setup for Linux (tested) and macOS (untested). Safe to re-run. No sudo.
set -e
cd "$(dirname "$0")"
PY=$(command -v python3 || command -v python || true)
if [ -z "$PY" ] || ! "$PY" -c 'import sys; sys.exit(sys.version_info < (3,10))'; then
  echo "Python 3.10 or newer is required. Install it from https://www.python.org/downloads/ (or: brew install python), then run ./install.sh again."
  exit 1
fi
[ -d .venv ] || "$PY" -m venv .venv || { rm -rf .venv; echo "Could not create .venv. On Debian/Ubuntu run: sudo apt install -y python3-venv libatomic1   then run ./install.sh again."; exit 1; }
. .venv/bin/activate
pip install -q -r requirements.txt
playwright install chromium || true
if ! python -c 'from playwright.sync_api import sync_playwright as s; p = s().start(); p.chromium.launch(headless=True).close(); p.stop()' >/dev/null 2>&1; then
  echo "The browser could not start (missing system libraries)."
  echo "On Debian/Ubuntu run:  sudo apt install -y libatomic1 && sudo .venv/bin/playwright install-deps chromium"
  echo "then run ./install.sh again."
  exit 1
fi
[ -f playlists.txt ] || cp playlists.example.txt playlists.txt
cat <<'MSG'

Setup done. Edit playlists.txt (your Spotify playlist links), then run:
  1) source .venv/bin/activate && python login.py
  2) python sync.py --limit 10 --name "Sync test" --only <one of your links>
MSG
