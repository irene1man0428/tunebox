"""YouTube Enhancer (formerly Tunebox) – a local YouTube music player/downloader.

Code updates: most releases change only this package and the web UI. The update button then downloads just
those files (a "code update", see updater.py) into the data folder instead of a whole new app. This file is
never replaced by one: it comes with the installed app and points the package at the newest code update
that fits it, so that `from tunebox import ...` loads the updated modules.
"""
import os as _os

# The installed app's "shell": everything a code update cannot replace (the Android app's Java code, the
# Windows launcher and installer, Python itself, the bundled packages such as yt-dlp, main.py and this file).
# Bump it in every release that changes any of those; code updates are made for one SHELL value only.
SHELL = 1

# Folder of the installed app's own code (tunebox/.. = app), whichever code ends up running.
_os.environ.setdefault("TUNEBOX_APP_DIR", _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))


def _use_code_update():
    """TUNEBOX_HOT (set by the Android app and by main.py in the installed Windows app): the folder that
    holds code updates. Its current.json names the one to use."""
    import json
    from pathlib import Path
    root = _os.environ.get("TUNEBOX_HOT")
    if not root:
        return None
    root = Path(root)
    try:
        version = str(json.loads((root / "current.json").read_text(encoding="utf-8"))["version"])
        d = root / version
        meta = json.loads((d / "update.json").read_text(encoding="utf-8"))
        if meta.get("shell") != SHELL or meta.get("version") != version or (d / ".bad").exists():
            return None
        if not (d / "tunebox" / "config.py").is_file() or not (d / "web" / "index.html").is_file():
            return None
        if not (d / ".ok").exists():     # first start with it: the server writes .ok once it is up
            if (d / ".trying").exists():   # the last start with it never got there: back to the app's own code
                (d / ".bad").write_text("start failed", encoding="utf-8")
                return None
            (d / ".trying").write_text("", encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError):
        return None
    __path__.insert(0, str(d / "tunebox"))
    _os.environ["TUNEBOX_HOT_ACTIVE"] = str(d)
    return version


CODE_UPDATE = _use_code_update()
