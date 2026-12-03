#!/usr/bin/env bash
# Builds dist/Prompt DLP.app and dist/PromptDLP-macOS.dmg on a Mac with Apple
# silicon. Run from anywhere:
#
#   bash packaging/build_macos.sh
#
# Builds in its own virtual environment under build/, so packages installed
# elsewhere do not end up in the app. Uses Python 3.11 or later: set PYTHON
# to choose one, otherwise python3 on the PATH.

set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON="${PYTHON:-python3}"
"$PYTHON" -c 'import sys; assert sys.version_info >= (3, 11), f"Python 3.11+ needed, found {sys.version.split()[0]}"'

echo "== virtual environment"
"$PYTHON" -m venv build/venv-macos
# shellcheck disable=SC1091
source build/venv-macos/bin/activate
pip install --quiet --upgrade pip
pip install --quiet -e ".[macos]" pyinstaller

echo "== app"
python packaging/make_icon.py
python -m PyInstaller --noconfirm --clean --distpath dist --workpath build/pyinstaller packaging/prompt-dlp-macos.spec
APP="dist/Prompt DLP.app"

# Unsigned for now (ADR-005): one ad-hoc signature over the whole bundle, so
# Apple silicon will run it and its parts agree with each other.
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"

echo "== self-test of the built app"
LOG="$HOME/Library/Logs/PromptDLP/selftest.log"
rm -f "$LOG"
if ! "$APP/Contents/MacOS/prompt-dlp" selftest; then
    cat "$LOG" || true
    echo "The built app failed its self-test." >&2
    exit 1
fi
cat "$LOG"

echo "== disk image"
STAGE=build/dmg
rm -rf "$STAGE"
mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"  # drag the app onto this to install
rm -f dist/PromptDLP-macOS.dmg
hdiutil create -volname "Prompt DLP" -srcfolder "$STAGE" -ov -format UDZO dist/PromptDLP-macOS.dmg
echo "wrote dist/PromptDLP-macOS.dmg"
