#!/usr/bin/env bash
# Builds the desktop app into ./dist. Needs Python 3.9+ with `pip install -r requirements.txt pyinstaller pywebview`
# (pywebview gives the app its own window; without it the app opens in your browser). Run from the repository root.
set -euo pipefail
python -m PyInstaller --noconfirm --clean --distpath dist --workpath build packaging/open-higgsfield.spec
