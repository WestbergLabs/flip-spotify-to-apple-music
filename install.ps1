# One-step setup for Windows PowerShell. Safe to re-run. No admin needed.
# If scripts are blocked:  powershell -ExecutionPolicy Bypass -File .\install.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$py = Get-Command py -ErrorAction SilentlyContinue
if ($py) { $py = "py" } else { $py = (Get-Command python -ErrorAction SilentlyContinue).Source }
if (-not $py -or -not ((& $py -c "import sys; print(int(sys.version_info >= (3,10)))") -eq "1")) {
    Write-Host "Python 3.10 or newer is required. Install it from https://www.python.org/downloads/ (tick 'Add python.exe to PATH'), then run install.ps1 again."
    exit 1
}
if (-not (Test-Path .venv)) { & $py -m venv .venv }
$vpy = ".\.venv\Scripts\python.exe"
& $vpy -m pip install -q -r requirements.txt
& $vpy -m playwright install chromium
if (-not (Test-Path playlists.txt)) { Copy-Item playlists.example.txt playlists.txt }
Write-Host @"

Setup done. Edit playlists.txt (your Spotify playlist links), then run:
  1) .\.venv\Scripts\python.exe login.py
  2) .\.venv\Scripts\python.exe sync.py --limit 10 --name "Sync test" --only <one of your links>
"@
