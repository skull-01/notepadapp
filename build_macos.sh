#!/usr/bin/env bash
# build_macos.sh - Build an arm64 Notepad.app with PyInstaller (Apple Silicon).
#
# Run ON an Apple Silicon Mac (cross-compilation is NOT supported):
#   chmod +x build_macos.sh
#   ./build_macos.sh
#
# Output: ./dist/Notepad.app  (double-clickable bundle)
#
# Requires a python.org or Homebrew python3 with a working Tk 8.6+
# (NOT /usr/bin/python3, whose Tk is broken). Set up PyInstaller first:
#   python3 -m venv .venv
#   source .venv/bin/activate
#   python3 -m pip install --upgrade pip -r requirements-build.txt
set -euo pipefail

ENTRY="notepad.py"
NAME="Notepad"
BUNDLE_ID="com.example.notepad"
ICON="app.icns"   # optional; only used if present (.icns, not .ico/.png)

# Sanity check: Tk must be importable in the build interpreter.
echo "Checking Python / Tk..."
python3 -c "import sys, tkinter; print(sys.version); print('Tk', tkinter.TkVersion)"

# Clean stale artifacts so flag changes take effect.
rm -rf build dist "${NAME}.spec"

PYI_ARGS=( --windowed --name "$NAME" --target-arch arm64 \
           --osx-bundle-identifier "$BUNDLE_ID" --clean --noconfirm )
if [ -f "$ICON" ]; then
    PYI_ARGS+=( --icon "$ICON" )
    echo "Using icon: $ICON"
fi
PYI_ARGS+=( "$ENTRY" )

echo "Running: python3 -m PyInstaller ${PYI_ARGS[*]}"
python3 -m PyInstaller "${PYI_ARGS[@]}"

# Strip the quarantine flag so the unsigned local build launches cleanly.
xattr -dr com.apple.quarantine "dist/${NAME}.app" 2>/dev/null || true

echo "Built: $(cd dist && pwd)/${NAME}.app"
echo "Verify arch: file dist/${NAME}.app/Contents/MacOS/${NAME}"
