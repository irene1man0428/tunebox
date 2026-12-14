"""YouTube Enhancer for macOS: the local server (the app window is window.py).

The Mac app's shell, like main.py of the Windows app (which it follows closely). window.py starts it as
    Contents/Resources/python/bin/python3 -E -s main.py --no-window --port 39117 --port-file <data>/server.json
with TUNEBOX_DATA set, and the server's own restart (code updates, settings) runs it again the same way.
Options: --console (log to the console), --no-window, --no-exit, --port N, --wait-port, --port-file F, --data-dir D
"""
from __future__ import annotations

import os
import sys

if sys.stdout is None or sys.stderr is None:
    _null = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    sys.stdout = sys.stdout or _null
    sys.stderr = sys.stderr or _null

# --data-dir has to take effect before tunebox.config is imported (used for testing).
for _i, _a in enumerate(sys.argv):
    if _a == "--data-dir" and _i + 1 < len(sys.argv):
        os.environ["TUNEBOX_DATA"] = sys.argv[_i + 1]
    elif _a.startswith("--data-dir="):
        os.environ["TUNEBOX_DATA"] = _a.split("=", 1)[1]

# tunebox/__init__.py decides afresh which code runs; a restart (or an app opened by the update helper) must not
# inherit the previous process's choice, which may name a code update that is gone.
for _k in ("TUNEBOX_HOT_ACTIVE", "TUNEBOX_APP_DIR"):
    os.environ.pop(_k, None)

_here = os.path.dirname(os.path.abspath(__file__))
if _here not in sys.path:   # -E -s and the isolated launcher leave the script's folder off sys.path
    sys.path.insert(0, _here)

# The installed app (…/YouTube Enhancer.app/Contents/Resources/python/bin/python3) runs code updates from the data
# folder (tunebox/__init__.py, tunebox/updater.py). A copy run from a source folder always runs its own code.
_bundle_python = os.path.join(os.path.dirname(_here), "python")
if os.environ.get("TUNEBOX_DATA") and os.path.realpath(sys.executable).startswith(os.path.realpath(_bundle_python) + os.sep):
    os.environ["TUNEBOX_HOT"] = os.path.join(os.environ["TUNEBOX_DATA"], "code-updates")

import argparse  # noqa: E402
import json  # noqa: E402
import logging  # noqa: E402
import socket  # noqa: E402
import subprocess  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import urllib.request  # noqa: E402
from logging.handlers import RotatingFileHandler  # noqa: E402

from tunebox import config  # noqa: E402

log = logging.getLogger("tunebox")
_local_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def parse_args():
    p = argparse.ArgumentParser(description=f"{config.APP_NAME} - YouTube music player")
    p.add_argument("--port", type=int, default=config.DEFAULT_PORT)
    p.add_argument("--no-window", action="store_true", help="do not open the app window")
    p.add_argument("--console", action="store_true", help="also log to the console")
    p.add_argument("--wait-port", action="store_true", help="wait until the port is free (used by restart)")
    p.add_argument("--no-exit", action="store_true", help="keep running after the window is closed")
    p.add_argument("--port-file", help="write the port the server listens on to this file (window.py reads it)")
    p.add_argument("--data-dir", help="use another data folder (for testing)")
    args, _unknown = p.parse_known_args()   # macOS may add arguments of its own (-psn_...)
    return args


def setup_logging(console: bool):
    handlers: list[logging.Handler] = [RotatingFileHandler(config.LOG_DIR / "tunebox.log", maxBytes=2_000_000,
                                                           backupCount=2, encoding="utf-8")]
    if console:
        handlers.append(logging.StreamHandler(sys.stderr))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=handlers, force=True)
    logging.getLogger("urllib3").setLevel(logging.WARNING)


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        # as uvicorn binds: a server that just stopped leaves TIME_WAIT connections, which would read as busy here
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def ping(port: int, timeout: float = 1.5) -> bool:
    try:
        with _local_opener.open(f"http://127.0.0.1:{port}/api/ping", timeout=timeout) as r:
            return json.loads(r.read()).get("app") == "tunebox"
    except Exception:  # noqa: BLE001
        return False


def write_port(path: str | None, port: int):
    if not path:
        return
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"port": port, "pid": os.getpid(), "version": config.VERSION}, f)
        os.replace(tmp, path)
    except OSError as e:
        log.warning("could not write %s: %s", path, e)


def open_window():
    """Started without --no-window (by hand): open the app, which shows the window for this server."""
    app = os.path.abspath(os.path.join(_here, "..", "..", ".."))
    if app.endswith(".app"):
        subprocess.Popen(["/usr/bin/open", app], close_fds=True)


def main():
    args = parse_args()
    setup_logging(args.console)
    port = args.port
    if args.wait_port:
        deadline = time.time() + 25
        while not port_free(port) and time.time() < deadline:
            time.sleep(0.3)
    if not port_free(port) and not ping(port):   # a server that is stopping: give it a moment
        deadline = time.time() + 6
        while not port_free(port) and not ping(port) and time.time() < deadline:
            time.sleep(0.3)
    if not port_free(port):
        if ping(port):
            log.info("%s is already running on port %s", config.APP_NAME, port)
            write_port(args.port_file, port)
            if not args.no_window:
                open_window()
            return
        for cand in range(port + 1, port + 40):
            if port_free(cand):
                log.info("port %s is busy; using %s", port, cand)
                port = cand
                break
        else:
            log.error("no free port found")
            return

    import uvicorn

    from tunebox.server import create_app

    asgi, app = create_app(port, no_exit=args.no_exit)
    server = uvicorn.Server(uvicorn.Config(asgi, host="127.0.0.1", port=port, log_config=None, access_log=False,
                                           timeout_graceful_shutdown=3, lifespan="on", ws="none"))
    app.state.server = server
    write_port(args.port_file, port)
    if not args.no_window:
        threading.Thread(target=lambda: (time.sleep(1.5), open_window()), daemon=True).start()
    log.info("%s %s listening on http://127.0.0.1:%s/ (macOS %s)", config.APP_NAME, config.VERSION, port,
             __import__("platform").mac_ver()[0])
    try:
        server.run()
    finally:
        log.info("%s stopped", config.APP_NAME)
        logging.shutdown()
        os._exit(0)  # don't wait for background worker threads


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log.exception("the server could not start")
        logging.shutdown()
        raise
