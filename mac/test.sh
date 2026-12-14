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
  for f in "$DATA"/logs/*.log "$T/window.err" "$T/window.out"; do
    [ -f "$f" ] || continue
    echo "::group::$(basename "$f")"; tail -n 120 "$f"; echo "::endgroup::"
  done
}
# Screenshots go into the job log too (base64 JPEG between markers), for reading without the artifact.
shot() {
  screencapture -x "$T/$1.png" || return 0
  sips -s format jpeg -s formatOptions 60 -Z 1280 "$T/$1.png" --out "$T/$1.jpg" >/dev/null 2>&1 || return 0
  echo "::group::screenshot $1"; echo "-----BEGIN SHOT $1-----"; base64 -i "$T/$1.jpg"; echo "-----END SHOT $1-----"; echo "::endgroup::"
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

echo "==> preflight: the bundled Python and its packages"
PY="$APP/Contents/Resources/python/bin/python3"
"$PY" -E -s -c "import objc, AppKit, WebKit, yt_dlp, starlette, uvicorn, mutagen, websockets, requests; print('imports ok')" \
  || fail "the bundled Python cannot import the app's packages"
echo "==> preflight: the server alone (port 39150, its own data folder)"
"$PY" -E -s "$APP/Contents/Resources/app/main.py" --no-window --no-exit --console --port 39150 --data-dir "$T/pre-data" \
  > "$T/pre-server.log" 2>&1 &
PRE=$!
ok=""
for _ in $(seq 1 60); do
  if curl -s --max-time 2 http://127.0.0.1:39150/api/ping | grep -q tunebox; then ok=1; break; fi
  sleep 1
done
kill "$PRE" 2>/dev/null; wait "$PRE" 2>/dev/null
if [ -z "$ok" ]; then tail -n 60 "$T/pre-server.log"; fail "main.py did not serve on its own"; fi
echo "server alone: ok"

echo "==> first start (Finder's way: open)"
START=$(date +%s)
open --stdout "$T/window.out" --stderr "$T/window.err" "$APP"
wait_ping 90 || { shot 0-no-server; ps -axo pid,command | grep -i "enhancer\|main.py" | grep -v grep; fail "the server did not answer within 90 s"; }
echo "server up after $(( $(date +%s) - START )) s"
api /api/status | tee "$T/status.json"; echo
pgrep -fl "$NAME.app/Contents/MacOS/" || fail "the window process is not running"
pgrep -fl "Resources/app/main.py" || fail "the server process is not running"
sleep 8
shot 1-start

echo "==> the page loaded in the window: it holds the live event stream (watchdog would stop the server otherwise)"
sleep 30
curl -s --max-time 2 http://127.0.0.1:39117/api/ping | grep -q tunebox || fail "the server stopped while the window was open"

echo "==> YouTube from this runner (informational)"
api "/api/search?q=%EC%95%84%EC%9D%B4%EC%9C%A0" 60 | head -c 600 > "$T/search.txt"; echo; head -c 300 "$T/search.txt"; echo
api "/api/v/home" 60 | head -c 300; echo
code=$(curl -s -o "$T/stream.bin" -w '%{http_code}' --max-time 60 -H 'Range: bytes=0-65535' http://127.0.0.1:39117/api/stream/dQw4w9WgXcQ)
echo "stream: HTTP $code, $(wc -c < "$T/stream.bin") bytes, $(file -b "$T/stream.bin" | head -c 80)"
shot 2-after-api

echo "==> quit (⌘Q) and the server stops by itself"
osascript -e "tell application \"$NAME\" to quit" || true
for _ in $(seq 1 60); do
  pgrep -f "Resources/app/main.py" >/dev/null || break
  sleep 1
done
pgrep -fl "$NAME.app/Contents/MacOS/" && fail "the window process is still running after quit"
pgrep -fl "Resources/app/main.py" && fail "the server is still running 60 s after quitting"
echo "stopped"

echo "==> pages in the window (YouTube home, a video, Music home)"
tour() {   # name, seconds to wait, script run on the page once it loads (as a person would click)
  open --stdout "$T/tour-$1.out" --stderr "$T/tour-$1.err" --env "YTE_TEST_JS=$3" "$APP"
  wait_ping 60 || fail "no server for the page $1"
  sleep "$2"
  shot "$1"
  osascript -e "tell application \"$NAME\" to quit" || true
  for _ in $(seq 1 10); do pgrep -f "$NAME.app/Contents/MacOS/" >/dev/null || break; sleep 1; done
  grep -h "test script" "$DATA/logs/window.log" | tail -n 1
  [ -s "$T/tour-$1.err" ] && { echo "::group::tour $1 stderr"; tail -n 40 "$T/tour-$1.err"; echo "::endgroup::"; }
  return 0
}
# click a mode on the start screen once the page is up (as a person would); the log shows the page before and after
pick() {
  cat <<JS
const st = () => 'start=' + document.getElementById('start').className + ' html=' + document.documentElement.className + ' hash=' + location.hash;
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
for (let i = 0; i < 80 && !document.getElementById('start-ver')?.textContent; i++) await wait(250);
const before = st();
document.querySelector('.mode[data-mode="$1"]').click();
await wait(1500);
const after = st();
${2:-}
return '$1: ' + before + ' -> ' + after;
JS
}
tour 4-youtube-home 15 "$(pick video)"
tour 5-watch 20 "$(pick video "location.hash = '#/v/watch?v=dQw4w9WgXcQ';")"
tour 6-music-home 15 "$(pick music)"
for _ in $(seq 1 60); do pgrep -f "Resources/app/main.py" >/dev/null || break; sleep 1; done

echo "==> start again: data kept, server reused or restarted"
open "$APP"
wait_ping 60 || fail "the second start did not answer"
sleep 6
shot 3-second-start
osascript -e "tell application \"$NAME\" to quit" || true
for _ in $(seq 1 60); do pgrep -f "Resources/app/main.py" >/dev/null || break; sleep 1; done
collect
echo "all good"
