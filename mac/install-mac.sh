#!/bin/bash
# YouTube Enhancer: install (or update) the Mac app from Terminal, without the "Open Anyway" step.
#   curl -fsSL https://github.com/irene1man0428/tunebox/releases/latest/download/install-mac.sh | bash
# Downloads the newest release for this Mac (Apple Silicon or Intel), checks its SHA-256 against latest.json,
# puts it in /Applications (or ~/Applications) and opens it. A file fetched with curl carries no quarantine flag,
# so Gatekeeper does not stop it.
set -euo pipefail
REPO=irene1man0428/tunebox
NAME="YouTube Enhancer"

case "$(uname -m)" in
  arm64) KEY=mac-arm64 ;;
  x86_64) KEY=mac-x64 ;;
  *) echo "이 Mac의 CPU($(uname -m))는 지원하지 않습니다."; exit 1 ;;
esac

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
echo "최신 버전 정보를 확인하는 중…"
curl -fsSL "https://github.com/$REPO/releases/latest/download/latest.json" -o "$TMP/latest.json"
INFO=$(osascript -l JavaScript -e 'function run(a){var j=JSON.parse(a[0]);var e=j[a[1]];if(!e)return "";return [j.version,e.url,e.sha256].join(" ")}' "$(cat "$TMP/latest.json")" "$KEY")
if [ -z "$INFO" ]; then echo "최신 릴리스에 이 Mac용 파일이 아직 없습니다. 잠시 후 다시 시도하세요."; exit 1; fi
read -r VERSION URL SHA <<<"$INFO"

echo "YouTube Enhancer $VERSION 내려받는 중…"
curl -fL --progress-bar "$URL" -o "$TMP/app.zip"
GOT=$(shasum -a 256 "$TMP/app.zip" | awk '{print $1}')
if [ "$GOT" != "$SHA" ]; then echo "내려받은 파일이 올바르지 않습니다. 다시 시도하세요."; exit 1; fi
ditto -x -k "$TMP/app.zip" "$TMP/x"

DEST=/Applications
if [ ! -w "$DEST" ]; then DEST="$HOME/Applications"; mkdir -p "$DEST"; fi
if pgrep -f "$NAME.app/Contents/MacOS/" >/dev/null 2>&1; then
  echo "실행 중인 YouTube Enhancer를 닫는 중…"
  osascript -e "tell application \"$NAME\" to quit" >/dev/null 2>&1 || true
  sleep 3
fi
rm -rf "$DEST/$NAME.app"
mv "$TMP/x/$NAME.app" "$DEST/$NAME.app"
xattr -dr com.apple.quarantine "$DEST/$NAME.app" 2>/dev/null || true
echo "설치했습니다: $DEST/$NAME.app"
open "$DEST/$NAME.app"
