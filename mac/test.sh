#!/bin/bash
# Checks a built app on the macOS runner: install it, start it like a user would, look at it, use its API, quit it.
#   mac/test.sh <out dir of build.sh>
# Leaves screenshots and the app's logs in <out>/test for the workflow's artifacts. Fails when the app does not
# start, does not show its page, or does not stop after quitting. Playback from YouTube is reported, not required
# (YouTube may refuse a data centre's address).
set -uo pipefail
OUT=$(cd "$1" && pwd)
NAME="YouTube Enhancer"
APP="/Applications/$NAME.app"
DATA="$HOME/Library/Application Support/$NAME"
T="$OUT/test"
mkdir -p "$T"
fail() { echo "::error::$*"; collect; exit 1; }
collect() {
  cp -R "$DATA/logs" "$T/logs" 2>/dev/null || true
  cp "$DATA/server.json" "$T/" 2>/dev/null || true
}
api() { curl -s --max-time "${2:-30}" -H 'X-Tunebox: 1' "http://127.0.0.1:39117$1"; }
wait_ping() {
  for _ in $(seq 1 "$1"); do
    if curl -s --max-time 2 http://127.0.0.1:39117/api/ping | grep -q tunebox; then return 0; fi
    sleep 1
  done
  return 1
}

echo "==> install into /Applications"
rm -rf "$APP" "$DATA"
ditto "$OUT/$NAME.app" "$APP"
codesign --verify --deep --strict "$APP" || fail "signature broken after copying"

echo "==> first start (Finder's way: open)"
START=$(date +%s)
open "$APP"
wait_ping 90 || fail "the server did not answer within 90 s"
echo "server up after $(( $(date +%s) - START )) s"
api /api/status | tee "$T/status.json"; echo
pgrep -fl "$NAME.app/Contents/MacOS/" || fail "the window process is not running"
pgrep -fl "Resources/app/main.py" || fail "the server process is not running"
sleep 8
screencapture -x "$T/1-start.png" || true

echo "==> the page loaded in the window: it holds the live event stream (watchdog would stop the server otherwise)"
sleep 30
curl -s --max-time 2 http://127.0.0.1:39117/api/ping | grep -q tunebox || fail "the server stopped while the window was open"

echo "==> YouTube from this runner (informational)"
api "/api/search?q=%EC%95%84%EC%9D%B4%EC%9C%A0" 60 | head -c 600 > "$T/search.txt"; echo; head -c 300 "$T/search.txt"; echo
api "/api/v/home" 60 | head -c 300; echo
code=$(curl -s -o "$T/stream.bin" -w '%{http_code}' --max-time 60 -H 'Range: bytes=0-65535' http://127.0.0.1:39117/api/stream/dQw4w9WgXcQ)
echo "stream: HTTP $code, $(wc -c < "$T/stream.bin") bytes, $(file -b "$T/stream.bin" | head -c 80)"
screencapture -x "$T/2-after-api.png" || true

echo "==> quit (⌘Q) and the server stops by itself"
osascript -e "tell application \"$NAME\" to quit" || true
for _ in $(seq 1 60); do
  pgrep -f "Resources/app/main.py" >/dev/null || break
  sleep 1
done
pgrep -fl "$NAME.app/Contents/MacOS/" && fail "the window process is still running after quit"
pgrep -fl "Resources/app/main.py" && fail "the server is still running 60 s after quitting"
echo "stopped"

echo "==> start again: data kept, server reused or restarted"
open "$APP"
wait_ping 60 || fail "the second start did not answer"
sleep 6
screencapture -x "$T/3-second-start.png" || true
osascript -e "tell application \"$NAME\" to quit" || true
sleep 2
collect
echo "all good"
