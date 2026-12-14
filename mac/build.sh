#!/bin/bash
# Builds YouTube Enhancer.app for this Mac's architecture and packs it as a .dmg (first install) and a .zip (the
# in-app update), both ad-hoc signed (no Apple Developer account: the first start asks for "Open Anyway").
#   mac/build.sh <code zip> <SHELL> <out dir>
# <code zip>: YouTube-Enhancer-code-<version>.zip of a release (tunebox/*.py without __init__.py, web/).
# <SHELL>:    that release's code shell (latest.json "code"."shell"), written into tunebox/__init__.py so that the
#             Mac app takes the same code updates as the Windows and Android apps.
# Runs on GitHub's macOS runners (.github/workflows/mac.yml); needs only the Xcode command line tools.
set -euo pipefail

CODE_ZIP=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
SHELL_NO=$2
OUT=$3
HERE=$(cd "$(dirname "$0")" && pwd)
PBS_TAG=20261211           # python-build-standalone release
PY_VER=3.14.11
PY_MINOR=3.14
NAME="YouTube Enhancer"

case "$(uname -m)" in
  arm64) PBS_ARCH=aarch64; ARCH=arm64; LABEL=apple-silicon ;;
  x86_64) PBS_ARCH=x86_64; ARCH=x64; LABEL=intel ;;
  *) echo "unknown architecture $(uname -m)"; exit 1 ;;
esac

VERSION=$(unzip -p "$CODE_ZIP" tunebox/config.py | sed -n 's/^VERSION = "\(.*\)"/\1/p')
[ -n "$VERSION" ] || { echo "no VERSION in $CODE_ZIP"; exit 1; }
echo "==> $NAME $VERSION ($ARCH), SHELL $SHELL_NO"

WORK=$(mktemp -d)
APP="$WORK/$NAME.app"
RES="$APP/Contents/Resources"
mkdir -p "$APP/Contents/MacOS" "$RES" "$OUT"

# ---------------------------------------------------------------- Python (relocatable CPython) and packages
PBS="cpython-$PY_VER+$PBS_TAG-$PBS_ARCH-apple-darwin-install_only_stripped.tar.gz"
curl -fsSL --retry 4 -o "$WORK/$PBS" "https://github.com/astral-sh/python-build-standalone/releases/download/$PBS_TAG/$PBS"
tar -xzf "$WORK/$PBS" -C "$RES"           # -> Resources/python
PYHOME="$RES/python"
PY="$PYHOME/bin/python3"
"$PY" -m pip install --quiet --no-cache-dir --disable-pip-version-check --no-warn-script-location \
  -r "$HERE/requirements.txt"
# Parts of the standard library the app never uses.
rm -rf "$PYHOME/lib/python$PY_MINOR/test" "$PYHOME/lib/python$PY_MINOR/idlelib" "$PYHOME/lib/python$PY_MINOR/tkinter" \
       "$PYHOME/lib/python$PY_MINOR/turtledemo" "$PYHOME/lib/tcl"* "$PYHOME/lib/tk"* "$PYHOME/lib/itcl"* \
       "$PYHOME/lib/thread"* "$PYHOME/share" "$PYHOME/lib/pkgconfig" || true
"$PY" -m pip list --disable-pip-version-check --format=freeze > "$WORK/packages.txt"

# ---------------------------------------------------------------- the app's code
mkdir -p "$RES/app"
cp "$HERE/app/main.py" "$HERE/app/window.py" "$RES/app/"
unzip -q "$CODE_ZIP" -d "$RES/app"
sed "s/^SHELL = [0-9]*/SHELL = $SHELL_NO/" "$HERE/app/tunebox_init.py" > "$RES/app/tunebox/__init__.py"
grep -q "^SHELL = $SHELL_NO\$" "$RES/app/tunebox/__init__.py"
# Compiled once here (the signed app must not change when it runs): unchecked-hash .pyc are never rewritten.
"$PY" -m compileall -q -j 0 --invalidation-mode unchecked-hash "$RES/app" "$PYHOME/lib/python$PY_MINOR" >/dev/null || true

# ---------------------------------------------------------------- the app's executable, Info.plist, icon
clang -O2 -Wall -mmacosx-version-min=11.0 "$HERE/launcher.c" -I"$PYHOME/include/python$PY_MINOR" \
  -L"$PYHOME/lib" -lpython$PY_MINOR -o "$APP/Contents/MacOS/$NAME"
# libpython is found next to the bundled Python, wherever the app is.
OLD=$(otool -L "$APP/Contents/MacOS/$NAME" | awk '/libpython/ {print $1}')
install_name_tool -change "$OLD" "@executable_path/../Resources/python/lib/libpython$PY_MINOR.dylib" "$APP/Contents/MacOS/$NAME"
otool -L "$APP/Contents/MacOS/$NAME"
rm -rf "$PYHOME/include"                  # only needed to build the executable
sed "s/@VERSION@/$VERSION/g" "$HERE/Info.plist" > "$APP/Contents/Info.plist"
printf 'APPL????' > "$APP/Contents/PkgInfo"
ICONSET="$WORK/AppIcon.iconset"
mkdir -p "$ICONSET"
for s in 16 32 128 256 512; do
  sips -z $s $s "$HERE/icon-1024.png" --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
  sips -z $((s * 2)) $((s * 2)) "$HERE/icon-1024.png" --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$RES/AppIcon.icns"

# ---------------------------------------------------------------- ad-hoc signature (inside out), then check it
xattr -cr "$APP"
find "$APP" -type f \( -name '*.so' -o -name '*.dylib' \) -print0 | xargs -0 codesign --force --sign - --timestamp=none
find "$PYHOME/bin" -type f -perm -u+x -print0 | while IFS= read -r -d '' f; do
  if file "$f" | grep -q Mach-O; then codesign --force --sign - --timestamp=none "$f"; fi
done
codesign --force --sign - --timestamp=none "$APP"
codesign --verify --deep --strict --verbose=2 "$APP"

# ---------------------------------------------------------------- .zip (updates) and .dmg (first install)
BASE="YouTube-Enhancer-$VERSION-mac-$LABEL"
ditto -c -k --sequesterRsrc --keepParent "$APP" "$OUT/$BASE.zip"
DMG_DIR="$WORK/dmg"
mkdir -p "$DMG_DIR"
ditto "$APP" "$DMG_DIR/$NAME.app"
ln -s /Applications "$DMG_DIR/Applications"
cp "$HERE/dmg/처음 열 때 읽어 주세요.txt" "$DMG_DIR/"
hdiutil create -quiet -volname "$NAME $VERSION" -srcfolder "$DMG_DIR" -fs HFS+ -format UDZO -ov "$OUT/$BASE.dmg"
cp "$WORK/packages.txt" "$OUT/packages-$ARCH.txt"
echo "$VERSION" > "$OUT/version.txt"
du -sh "$APP" "$OUT/$BASE.zip" "$OUT/$BASE.dmg"
# the built app stays for the tests that follow (mac/test.sh)
rm -rf "$OUT/$NAME.app"
ditto "$APP" "$OUT/$NAME.app"
