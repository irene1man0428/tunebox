#!/bin/bash
# The update button of the Mac app, against a local test feed (TUNEBOX_UPDATE_URL):
#   1. code update: a newer code zip for the same SHELL -> downloaded, applied by a restart, the version changes;
#   2. full update: a newer app (.zip) for another SHELL -> the app replaces itself in /Applications and reopens.
#   mac/test-update.sh <out dir of build.sh> <SHELL>
# Run after mac/test.sh (the app is installed in /Applications and not running).
set -uo pipefail
OUT=$(cd "$1" && pwd)
SHELL_NO=$2
NAME="YouTube Enhancer"
APP="/Applications/$NAME.app"
DATA="$HOME/Library/Application Support/$NAME"
PY="$APP/Contents/Resources/python/bin/python3"
T="$OUT/test-update"
FEED="$T/feed"
mkdir -p "$FEED"
# Releases before the Mac app (1.6.3 and older) have no Mac updater in their code: nothing to test there.
if ! grep -q "mac-arm64" "$APP/Contents/Resources/app/tunebox/updater.py"; then
  echo "::warning::this code has no Mac updater yet (it comes with the release after 1.6.3): update test skipped"
  exit 0
fi
fail() {
  echo "::error::$*"
  for f in "$DATA"/logs/*.log; do echo "::group::$(basename "$f")"; tail -n 80 "$f"; echo "::endgroup::"; done
  exit 1
}
api() { curl -s --max-time 30 -H 'X-Tunebox: 1' "$@"; }
version() { curl -s --max-time 3 http://127.0.0.1:39117/api/status | "$PY" -c "import json,sys; print(json.load(sys.stdin).get('version',''))" 2>/dev/null; }
wait_version() {
  for _ in $(seq 1 "$2"); do [ "$(version)" = "$1" ] && return 0; sleep 1; done
  return 1
}
manifest() {   # version, code zip, code shell, [full zip]
  "$PY" - "$@" <<'EOF'
import hashlib, json, os, sys
v, code, shell = sys.argv[1], sys.argv[2], int(sys.argv[3])
full = sys.argv[4] if len(sys.argv) > 4 else None
def entry(p):
    return {"url": "http://127.0.0.1:8765/" + os.path.basename(p), "size": os.path.getsize(p),
            "sha256": hashlib.sha256(open(p, "rb").read()).hexdigest()}
m = {"version": v, "date": "2026-12-14", "notes": "test", "code": {**entry(code), "shell": shell}}
if full:
    m["mac-arm64"] = m["mac-x64"] = entry(full)
json.dump(m, open(os.path.join(os.path.dirname(code), "latest.json"), "w"), indent=2)
print(json.dumps(m))
EOF
}

echo "==> test feed on 127.0.0.1:8765"
(cd "$FEED" && exec "$PY" -m http.server 8765 --bind 127.0.0.1) > "$T/feed.log" 2>&1 &
FEEDPID=$!
trap 'kill $FEEDPID 2>/dev/null' EXIT

echo "==> 1. code update to 9.9.1"
STAGE="$T/code"
mkdir -p "$STAGE"
ditto "$APP/Contents/Resources/app/tunebox" "$STAGE/tunebox"
ditto "$APP/Contents/Resources/app/web" "$STAGE/web"
rm -rf "$STAGE/tunebox/__init__.py" "$STAGE"/tunebox/__pycache__
sed -i '' 's/^VERSION = ".*"/VERSION = "9.9.1"/' "$STAGE/tunebox/config.py"
(cd "$STAGE" && zip -q -r "$FEED/code-9.9.1.zip" tunebox web -x '*/__pycache__/*')
manifest 9.9.1 "$FEED/code-9.9.1.zip" "$SHELL_NO"
# a server left from before would not know the test feed: start from nothing running
if pgrep -f "$NAME.app/Contents/MacOS/" >/dev/null; then osascript -e "tell application \"$NAME\" to quit" >/dev/null 2>&1 || true; fi
pkill -f "Resources/app/main.py" 2>/dev/null; sleep 2
open --env TUNEBOX_UPDATE_URL=http://127.0.0.1:8765/latest.json "$APP"
for _ in $(seq 1 60); do curl -s --max-time 2 http://127.0.0.1:39117/api/ping | grep -q tunebox && break; sleep 1; done
BEFORE=$(version); echo "running $BEFORE"
api "http://127.0.0.1:39117/api/app-update?force=1"; echo
api -X POST http://127.0.0.1:39117/api/app-update; echo
for _ in $(seq 1 60); do
  S=$(api http://127.0.0.1:39117/api/app-update/state); echo "$S" | grep -q '"ready"' && break; sleep 1
done
echo "$S"
echo "$S" | grep -q '"ready"' || fail "the code update was not downloaded"
api -X POST http://127.0.0.1:39117/api/restart; echo
wait_version 9.9.1 60 || fail "the restarted server does not run the code update (version $(version))"
echo "code update: $BEFORE -> $(version)"
ls "$DATA/code-updates"

echo "==> 2. full update to 9.9.2 (another SHELL)"
NEW="$T/full/$NAME.app"
mkdir -p "$T/full"
ditto "$OUT/$NAME.app" "$NEW"
sed -i '' 's/^VERSION = ".*"/VERSION = "9.9.2"/' "$NEW/Contents/Resources/app/tunebox/config.py"
"$PY" -m compileall -q -f --invalidation-mode unchecked-hash "$NEW/Contents/Resources/app/tunebox/config.py"
/usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString 9.9.2" "$NEW/Contents/Info.plist"
codesign --force --sign - --timestamp=none "$NEW"
ditto -c -k --sequesterRsrc --keepParent "$NEW" "$FEED/full-9.9.2.zip"
manifest 9.9.2 "$FEED/code-9.9.1.zip" $((SHELL_NO + 100)) "$FEED/full-9.9.2.zip"
api "http://127.0.0.1:39117/api/app-update?force=1"; echo
api -X POST http://127.0.0.1:39117/api/app-update; echo
wait_version 9.9.2 180 || fail "the app did not come back as 9.9.2 (version $(version))"
echo "full update: now $(version)"
/usr/libexec/PlistBuddy -c "Print :CFBundleShortVersionString" "$APP/Contents/Info.plist"
codesign --verify --deep --strict "$APP" || fail "the updated app's signature is broken"
[ -d "$DATA/code-updates" ] && ls -la "$DATA/code-updates"
grep -h "previous update\|removing code updates" "$DATA"/logs/*.log | tail -3
ls -a /Applications | grep -i enhancer
screencapture -x "$T/after-full-update.png" || true
osascript -e "tell application \"$NAME\" to quit" || true
echo "updates: all good"
