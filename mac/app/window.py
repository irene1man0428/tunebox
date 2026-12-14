"""YouTube Enhancer for macOS: the app window.

The app's own executable (launcher.c) runs this with the bundled Python. It starts the local server (main.py, a
separate process, as Tunebox.exe does on Windows) unless one is already running, and shows the UI in a native
window (WKWebView, the engine of Safari). Closing the window quits the app; the server then stops by itself
(the "창을 닫으면 종료" setting, see server.py's watchdog), after any download that is still running.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from logging.handlers import RotatingFileHandler
from pathlib import Path

import objc
from AppKit import (
    NSAlert,
    NSApplication,
    NSApplicationActivationPolicyRegular,
    NSAppearance,
    NSBackingStoreBuffered,
    NSColor,
    NSEventModifierFlagCommand,
    NSEventModifierFlagControl,
    NSEventModifierFlagOption,
    NSEventModifierFlagShift,
    NSMenu,
    NSMenuItem,
    NSModalResponseOK,
    NSOpenPanel,
    NSScreen,
    NSWindow,
    NSWindowStyleMaskClosable,
    NSWindowStyleMaskMiniaturizable,
    NSWindowStyleMaskResizable,
    NSWindowStyleMaskTitled,
    NSWorkspace,
)
from Foundation import NSURL, NSMakeRect, NSMakeSize, NSObject, NSProcessInfo, NSURLRequest
from WebKit import WKWebView, WKWebViewConfiguration

APP_NAME = "YouTube Enhancer"
DEFAULT_PORT = 39117
HERE = Path(__file__).resolve().parent                 # Contents/Resources/app
RESOURCES = HERE.parent                                # Contents/Resources
APP_BUNDLE = RESOURCES.parent.parent                   # YouTube Enhancer.app
PYTHON = RESOURCES / "python" / "bin" / "python3"
DATA = Path(os.environ.get("TUNEBOX_DATA") or Path.home() / "Library" / "Application Support" / APP_NAME)
PORT_FILE = DATA / "server.json"
BG = (0x0f / 255, 0x0f / 255, 0x0f / 255)              # YouTube's dark background, behind the page while it loads

log = logging.getLogger("window")
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def setup_logging():
    logs = DATA / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=[RotatingFileHandler(logs / "window.log", maxBytes=500_000, backupCount=1,
                                                      encoding="utf-8")], force=True)


def ping(port: int, timeout: float = 1.0) -> bool:
    try:
        with _opener.open(f"http://127.0.0.1:{port}/api/ping", timeout=timeout) as r:
            return json.loads(r.read()).get("app") == "tunebox"
    except Exception:  # noqa: BLE001
        return False


def known_port() -> int | None:
    """Port of a server that answers: the one in server.json (written by main.py), else the default one."""
    try:
        port = int(json.loads(PORT_FILE.read_text(encoding="utf-8"))["port"])
        if ping(port):
            return port
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return DEFAULT_PORT if ping(DEFAULT_PORT) else None


def server_env() -> dict:
    env = dict(os.environ)
    env["TUNEBOX_DATA"] = str(DATA)
    # Apps started from the Finder get a bare PATH: add the bundled tools and Homebrew's (ffmpeg, node).
    extra = [str(RESOURCES / "bin"), "/opt/homebrew/bin", "/usr/local/bin"]
    env["PATH"] = os.pathsep.join([*extra, env.get("PATH") or "/usr/bin:/bin:/usr/sbin:/sbin"])
    # An app opened by the update helper inherits the old server's environment: drop what names its code.
    for k in ("PYTHONHOME", "PYTHONPATH", "TUNEBOX_HOT", "TUNEBOX_HOT_ACTIVE", "TUNEBOX_APP_DIR", "TUNEBOX_WEB"):
        env.pop(k, None)
    return env


def _vkey(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def drop_old_code_updates():
    """A newer app (installed from a .dmg or by the update button) runs its own code, not a code update that was
    downloaded for an older one: like the Windows installer (Common.DropCodeUpdates), remove those."""
    hot = DATA / "code-updates"
    try:
        current = json.loads((hot / "current.json").read_text(encoding="utf-8"))["version"]
        own = re.search(r'^VERSION\s*=\s*"([^"]+)"', (HERE / "tunebox" / "config.py").read_text(encoding="utf-8"), re.M)
    except (OSError, ValueError, KeyError, TypeError):
        return
    if own and _vkey(str(current)) <= _vkey(own.group(1)):
        log.info("removing code updates up to %s (this app is %s)", current, own.group(1))
        shutil.rmtree(hot, ignore_errors=True)


def start_server() -> subprocess.Popen:
    try:
        PORT_FILE.unlink()
    except OSError:
        pass
    drop_old_code_updates()
    args = [str(PYTHON), "-E", "-s", str(HERE / "main.py"), "--no-window", "--port", str(DEFAULT_PORT),
            "--port-file", str(PORT_FILE)]
    log.info("starting the server: %s", " ".join(args))
    # What the server prints before its own log is set up (a failed start) goes to logs/server-stderr.log.
    err = DATA / "logs" / "server-stderr.log"
    try:
        err.parent.mkdir(parents=True, exist_ok=True)
        if err.exists() and err.stat().st_size > 256_000:
            err.unlink()
        out = open(err, "ab")  # noqa: SIM115 (the server keeps it)
    except OSError:
        out = subprocess.DEVNULL
    # A session of its own: the server outlives this window process (it stops by itself, see the docstring).
    try:
        return subprocess.Popen(args, cwd=str(HERE), env=server_env(), stdin=subprocess.DEVNULL,
                                stdout=out, stderr=out, start_new_session=True)
    finally:
        if out is not subprocess.DEVNULL:
            out.close()


def wait_for_server(proc: subprocess.Popen | None, timeout: float = 60) -> int | None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        port = known_port()
        if port:
            return port
        if proc is not None and proc.poll() is not None:   # it stopped: another copy may have won the port
            port = known_port()
            if port:
                return port
            log.error("the server exited with %s", proc.returncode)
            return None
        time.sleep(0.25)
    return None


LOADING = """<!doctype html><meta charset="utf-8"><style>
html,body{margin:0;height:100%;background:#0f0f0f;color:#aaa;font:15px -apple-system,BlinkMacSystemFont,sans-serif}
body{display:flex;align-items:center;justify-content:center;flex-direction:column;gap:18px}
.s{width:34px;height:34px;border:3px solid #333;border-top-color:#ff4d6d;border-radius:50%;animation:r .9s linear infinite}
@keyframes r{to{transform:rotate(360deg)}} a{color:#3ea6ff}</style><body>{BODY}</body>"""
STARTING = LOADING.replace("{BODY}", '<div class="s"></div><div>YouTube Enhancer를 시작하는 중…</div>')
FAILED = LOADING.replace("{BODY}", '<div style="text-align:center;line-height:1.7">앱 서버를 시작하지 못했습니다.<br>'
                         '<a href="yte://retry">다시 시도</a> · <a href="yte://logs">로그 폴더 열기</a></div>')


class AppDelegate(NSObject):
    """The app, its window and the WKWebView's delegates (navigation and UI)."""

    def init(self):
        self = objc.super(AppDelegate, self).init()
        if self is None:
            return None
        self.port = None
        self.window = None
        self.web = None
        self.activity = None
        return self

    # ------------------------------------------------------------------ app
    def applicationDidFinishLaunching_(self, _note):
        self.build_menu()
        self.build_window()
        self.window.makeKeyAndOrderFront_(None)
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        # Playing in the background must not be slowed down by App Nap.
        self.activity = NSProcessInfo.processInfo().beginActivityWithOptions_reason_(
            0x00FFFFFF & ~(1 << 20), "Playing media")
        self.connect()

    def applicationShouldTerminateAfterLastWindowClosed_(self, _app):
        return True

    def applicationShouldHandleReopen_hasVisibleWindows_(self, _app, visible):
        if not visible and self.window is not None:
            self.window.makeKeyAndOrderFront_(None)
        return True

    @objc.python_method
    def connect(self):
        """Show the page of a running server, or start one first (in the background)."""
        self.web.loadHTMLString_baseURL_(STARTING, None)

        def run():
            port = known_port()
            if not port:
                port = wait_for_server(start_server())
            self.performSelectorOnMainThread_withObject_waitUntilDone_("serverReady:", port or 0, False)
        threading.Thread(target=run, name="server-start", daemon=True).start()

    def serverReady_(self, port):
        port = int(port or 0)
        if not port:
            log.error("no server")
            self.web.loadHTMLString_baseURL_(FAILED, None)
            return
        self.port = port
        log.info("server on port %s", port)
        start = os.environ.pop("YTE_START_PATH", "")   # tests: open this page (e.g. #/v) instead of the start page
        self.app_nav = self.web.loadRequest_(NSURLRequest.requestWithURL_(NSURL.URLWithString_(
            f"http://127.0.0.1:{port}/{start}")))

    # ------------------------------------------------------------------ window
    @objc.python_method
    def build_window(self):
        screen = NSScreen.mainScreen().visibleFrame()
        w, h = min(1360, screen.size.width - 80), min(900, screen.size.height - 60)
        style = (NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskMiniaturizable
                 | NSWindowStyleMaskResizable)
        win = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(NSMakeRect(0, 0, w, h), style,
                                                                          NSBackingStoreBuffered, False)
        win.setTitle_(APP_NAME)
        win.setMinSize_(NSMakeSize(360, 480))
        win.setBackgroundColor_(NSColor.colorWithRed_green_blue_alpha_(*BG, 1.0))
        win.setTitlebarAppearsTransparent_(True)    # the title bar takes the page's dark background
        win.setAppearance_(NSAppearance.appearanceNamed_("NSAppearanceNameDarkAqua"))
        win.setReleasedWhenClosed_(False)
        win.center()
        win.setFrameAutosaveName_("MainWindow")       # size and place are kept from the last time
        win.setCollectionBehavior_(1 << 7)            # NSWindowCollectionBehaviorFullScreenPrimary

        cfg = WKWebViewConfiguration.alloc().init()
        cfg.setMediaTypesRequiringUserActionForPlayback_(0)   # the queue's next song starts by itself
        try:
            cfg.setAllowsAirPlayForMediaPlayback_(True)
        except AttributeError:
            pass
        prefs = cfg.preferences()
        try:
            prefs.setElementFullscreenEnabled_(True)          # the video player's full screen (macOS 12.3+)
        except AttributeError:
            prefs.setValue_forKey_(True, "fullScreenEnabled")
        try:
            prefs.setValue_forKey_(False, "backspaceKeyNavigationEnabled")
        except Exception:  # noqa: BLE001
            pass
        if os.environ.get("YTE_DEBUG"):
            prefs.setValue_forKey_(True, "developerExtrasEnabled")
        web = WKWebView.alloc().initWithFrame_configuration_(win.contentView().bounds(), cfg)
        web.setAutoresizingMask_(18)                          # width and height follow the window
        web.setNavigationDelegate_(self)
        web.setUIDelegate_(self)
        web.setAllowsBackForwardNavigationGestures_(False)
        web.setAllowsMagnification_(False)
        try:
            web.setValue_forKey_(False, "drawsBackground")    # no white flash before the page paints
        except Exception:  # noqa: BLE001
            pass
        if os.environ.get("YTE_DEBUG"):
            try:
                web.setInspectable_(True)
            except AttributeError:
                pass
        win.setContentView_(web)
        self.window, self.web = win, web

    # ------------------------------------------------------------------ menus
    @objc.python_method
    def build_menu(self):
        bar = NSMenu.alloc().init()

        def submenu(title):
            item = NSMenuItem.alloc().init()
            menu = NSMenu.alloc().initWithTitle_(title)
            item.setSubmenu_(menu)
            bar.addItem_(item)
            return menu

        def add(menu, title, action, key="", mods=NSEventModifierFlagCommand, target=None):
            it = menu.addItemWithTitle_action_keyEquivalent_(title, action, key)
            it.setKeyEquivalentModifierMask_(mods)
            if target is not None:
                it.setTarget_(target)
            return it

        app = submenu(APP_NAME)
        add(app, f"{APP_NAME} 정보", "orderFrontStandardAboutPanel:")
        app.addItem_(NSMenuItem.separatorItem())
        add(app, "설정…", "openSettings:", ",", target=self)
        add(app, "업데이트 확인…", "openSettings:", "", target=self)
        app.addItem_(NSMenuItem.separatorItem())
        add(app, f"{APP_NAME} 가리기", "hide:", "h")
        add(app, "기타 가리기", "hideOtherApplications:", "h", NSEventModifierFlagCommand | NSEventModifierFlagOption)
        add(app, "모두 보기", "unhideAllApplications:")
        app.addItem_(NSMenuItem.separatorItem())
        add(app, f"{APP_NAME} 종료", "terminate:", "q")

        edit = submenu("편집")   # without these, ⌘C / ⌘V / ⌘A do nothing in the page
        add(edit, "실행 취소", "undo:", "z")
        add(edit, "실행 복귀", "redo:", "z", NSEventModifierFlagCommand | NSEventModifierFlagShift)
        edit.addItem_(NSMenuItem.separatorItem())
        add(edit, "오려두기", "cut:", "x")
        add(edit, "복사하기", "copy:", "c")
        add(edit, "붙여넣기", "paste:", "v")
        add(edit, "전체 선택", "selectAll:", "a")

        view = submenu("보기")
        add(view, "새로 고침", "reloadPage:", "r", target=self)
        view.addItem_(NSMenuItem.separatorItem())
        add(view, "실제 크기", "zoomReset:", "0", target=self)
        add(view, "확대", "zoomIn:", "=", target=self)
        add(view, "축소", "zoomOut:", "-", target=self)
        view.addItem_(NSMenuItem.separatorItem())
        add(view, "전체 화면", "toggleFullScreen:", "f", NSEventModifierFlagCommand | NSEventModifierFlagControl)

        win = submenu("윈도우")
        add(win, "최소화", "performMiniaturize:", "m")
        add(win, "확대/축소", "performZoom:", "")
        add(win, "닫기", "performClose:", "w")
        NSApplication.sharedApplication().setWindowsMenu_(win)

        helpm = submenu("도움말")
        add(helpm, "다운로드 폴더 열기", "openMusic:", "", target=self)
        add(helpm, "로그 폴더 열기", "openLogs:", "", target=self)
        add(helpm, "릴리스 페이지", "openReleases:", "", target=self)
        NSApplication.sharedApplication().setHelpMenu_(helpm)
        NSApplication.sharedApplication().setMainMenu_(bar)

    def openSettings_(self, _sender):
        self.window.makeKeyAndOrderFront_(None)
        if self.port:
            self.web.evaluateJavaScript_completionHandler_("location.hash = '#/settings'", None)

    def reloadPage_(self, _sender):
        if self.port and not ping(self.port):
            self.connect()
        else:
            self.web.reload_(None)

    def zoomReset_(self, _sender):
        self.web.setPageZoom_(1.0)

    def zoomIn_(self, _sender):
        self.web.setPageZoom_(min(3.0, self.web.pageZoom() + 0.1))

    def zoomOut_(self, _sender):
        self.web.setPageZoom_(max(0.5, self.web.pageZoom() - 0.1))

    def openLogs_(self, _sender):
        NSWorkspace.sharedWorkspace().openURL_(NSURL.fileURLWithPath_(str(DATA / "logs")))

    def openMusic_(self, _sender):
        path = Path.home() / "Music" / APP_NAME
        try:
            path = Path(json.loads((DATA / "settings.json").read_text(encoding="utf-8"))["music_dir"])
        except (OSError, ValueError, KeyError, TypeError):
            pass
        path.mkdir(parents=True, exist_ok=True)
        NSWorkspace.sharedWorkspace().openURL_(NSURL.fileURLWithPath_(str(path)))

    def openReleases_(self, _sender):
        NSWorkspace.sharedWorkspace().openURL_(NSURL.URLWithString_("https://github.com/irene1man0428/tunebox/releases/latest"))

    # ------------------------------------------------------------------ WKNavigationDelegate
    @objc.python_method
    def own(self, url) -> bool:
        return (url is not None and url.scheme() in ("http", "https") and url.host() in ("127.0.0.1", "localhost")
                and self.port is not None and url.port() is not None and int(url.port()) == self.port)

    def webView_decidePolicyForNavigationAction_decisionHandler_(self, web, action, handler):
        url = action.request().URL()
        scheme = url.scheme() if url is not None else ""
        if scheme == "yte":
            handler(0)
            if url.host() == "retry":
                self.connect()
            elif url.host() == "logs":
                self.openLogs_(None)
            return
        if scheme in ("about", "data", "blob") or self.own(url):
            handler(1)
            return
        # Any other page (a link in a description, YouTube itself): the user's browser, never this window.
        if action.targetFrame() is None or action.targetFrame().isMainFrame():
            if scheme in ("http", "https", "mailto"):
                NSWorkspace.sharedWorkspace().openURL_(url)
            handler(0)
            return
        handler(1)   # embedded frames of the page

    def webView_didFinishNavigation_(self, web, nav):
        app_nav = getattr(self, "app_nav", None)   # (not the "starting" page that this load replaced)
        on_app = bool(nav is not None and app_nav is not None and nav.isEqual_(app_nav))
        script = os.environ.pop("YTE_TEST_JS", "") if on_app else ""   # tests: act on the app's page, once
        if script:   # the body of an async function: it may await; what it returns goes to the log
            def done(result, error):
                try:
                    log.info("test script: %s", error.localizedDescription() if error else result)
                except Exception:  # noqa: BLE001
                    log.exception("test script")
            from WebKit import WKContentWorld
            web.callAsyncJavaScript_arguments_inFrame_inContentWorld_completionHandler_(
                script, {}, None, WKContentWorld.pageWorld(), done)

    def webView_didFailProvisionalNavigation_withError_(self, web, nav, error):
        log.info("page did not load: %s", error.localizedDescription())
        if self.port and not ping(self.port):   # the server went away (update, crash): start again
            self.connect()

    def webViewWebContentProcessDidTerminate_(self, web):
        log.warning("the page's process ended; reloading")
        web.reload()

    # ------------------------------------------------------------------ WKUIDelegate
    def webView_createWebViewWithConfiguration_forNavigationAction_windowFeatures_(self, web, cfg, action, features):
        url = action.request().URL()   # target="_blank" / window.open: the user's browser
        if url is not None and url.scheme() in ("http", "https"):
            if self.own(url):
                web.loadRequest_(action.request())
            else:
                NSWorkspace.sharedWorkspace().openURL_(url)
        return None

    def webView_runOpenPanelWithParameters_initiatedByFrame_completionHandler_(self, web, params, frame, handler):
        panel = NSOpenPanel.openPanel()
        panel.setCanChooseFiles_(True)
        panel.setCanChooseDirectories_(False)
        panel.setAllowsMultipleSelection_(bool(params.allowsMultipleSelection()))
        if panel.runModal() == NSModalResponseOK:
            handler(panel.URLs())
        else:
            handler(None)

    def webView_runJavaScriptAlertPanelWithMessage_initiatedByFrame_completionHandler_(self, web, msg, frame, handler):
        alert = NSAlert.alloc().init()
        alert.setMessageText_(msg)
        alert.runModal()
        handler()

    def webView_runJavaScriptConfirmPanelWithMessage_initiatedByFrame_completionHandler_(self, web, msg, frame, handler):
        alert = NSAlert.alloc().init()
        alert.setMessageText_(msg)
        alert.addButtonWithTitle_("확인")
        alert.addButtonWithTitle_("취소")
        handler(alert.runModal() == 1000)   # NSAlertFirstButtonReturn


def main():
    setup_logging()
    log.info("%s window starting (%s, Python %s)", APP_NAME, APP_BUNDLE, sys.version.split()[0])
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyRegular)
    delegate = AppDelegate.alloc().init()
    app.setDelegate_(delegate)
    app.run()


if __name__ == "__main__":
    main()
