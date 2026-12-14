# YouTube Enhancer for macOS

The Mac app is built here, on GitHub's macOS runners, from the same code as the Windows and Android apps.
Nothing on the PC changes: `installer/publish.ps1` publishes a release as before. The Mac build is **not** automatic
(the owner's call): run [`.github/workflows/mac.yml`](../.github/workflows/mac.yml) by hand from the Actions tab
(mac → Run workflow) with a release tag and "upload" ticked. It

1. downloads the release's `latest.json` and its code zip (`tunebox/*.py` without `__init__.py`, `web/`),
2. builds `YouTube Enhancer.app` for Apple Silicon (`macos-15`) and Intel (`macos-15-intel`) with `build.sh`,
3. tests it with `test.sh` (start, page, YouTube API, quit, screenshots) and `test-update.sh` (code update and
   full update against a local feed),
4. attaches `YouTube-Enhancer-<version>-mac-apple-silicon.dmg/.zip`, `…-mac-intel.dmg/.zip` and
   `install-mac.sh` to the release, adds `mac-arm64` / `mac-x64` to its `latest.json` (`manifest.py`) and a Mac
   section to its notes.

Without "upload" it only builds and tests. Mac apps take code updates from any release with the same SHELL, Mac
files or not; a release that bumps SHELL needs this run, or Mac apps cannot update to it. `install-mac.sh`
installs from the newest release that has Mac files.

## What is in the app

| File | Role |
| --- | --- |
| `launcher.c` | `Contents/MacOS/YouTube Enhancer`: embeds the bundled Python and runs `window.py`, so the Dock and the menu bar show the app, not "Python". |
| `app/window.py` | The window (PyObjC + WKWebView, Safari's engine), menus, and starting the server. Closing the window quits the app; the server then stops by itself. |
| `app/main.py` | The server (the Mac copy of the Windows `app/main.py`), run as `python3 -E -s main.py --no-window`. Sets `TUNEBOX_HOT` so that code updates apply. |
| `app/tunebox_init.py` | Copy of the shared `tunebox/__init__.py` (code-update loader); `build.sh` writes the release's SHELL into it. |
| `Info.plist`, `icon-1024.png`, `dmg/` | Bundle metadata, icon, the note shown in the .dmg. |
| `requirements.txt` | Packages of the bundled Python (python-build-standalone 3.14). |
| `install-mac.sh` | `curl -fsSL https://raw.githubusercontent.com/irene1man0428/tunebox/main/mac/install-mac.sh \| bash`: installs without the Gatekeeper step. |

Paths on the Mac: app data `~/Library/Application Support/YouTube Enhancer` (logs in `logs/`), downloads
`~/Music/YouTube Enhancer`.

## Updates

* **Code updates** work as on Windows: the Mac app's SHELL is the release's code SHELL, so it takes the same
  code zip.
* **Full updates** (a release with another SHELL): `tunebox/updater.py` downloads the `.zip` for this Mac, a
  helper swaps the app in place and reopens it. A newer app drops older code updates on its first start.
* Changing `window.py`, `main.py`, `launcher.c` or the bundled packages reaches existing Mac apps only through a
  full update: bump SHELL in that release, as for the Windows/Android shells.

## Signing

The app is ad-hoc signed (no Apple Developer account). A downloaded .dmg therefore needs, once,
System Settings → Privacy & Security → **Open Anyway**; `install-mac.sh` avoids that step. With an Apple
Developer ID, `build.sh` would sign with it and notarize instead.

## Branch builds

Pushing to a `claude/**` branch builds and tests without uploading. If the branch has `mac/dev/code.zip` (and
`mac/dev/shell.txt`), that code is used instead of the latest release's; never merge `mac/dev/` into main.
