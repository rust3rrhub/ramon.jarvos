
from __future__ import annotations

import asyncio
import concurrent.futures
import importlib.util
import os
import platform
import shutil
import subprocess
import threading
import webbrowser
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from core import appidentity, outcome

# Importing playwright cost 198 ms at every launch, paid by action discovery
# whether or not a browser was ever opened. It is the second-largest import in
# the project after pyautogui, and together the two were 78% of all module
# import time on the boot path.
#
# WHY THIS STILL RAISES WHEN PLAYWRIGHT IS MISSING
#     The eager import had a second job nobody wrote down: when playwright was
#     absent this module failed to load, action_loader dropped it, and the model
#     was never offered a browser tool it could not serve. Deferring the import
#     without keeping that would declare `browser_control` on a machine that
#     cannot run it — the model would call it, get an exception, and describe a
#     page it never opened. Exactly the failure mode this project spent Mark LVI
#     removing from local engines.
#
#     So the check stays at module scope and still stops the module loading; it
#     just asks find_spec instead of executing the package. 1 ms instead of 198,
#     same outcome, and a sentence that says what to install.
if importlib.util.find_spec("playwright") is None:      # pragma: no cover
    raise ImportError(
        "browser_control needs playwright, which is not installed. "
        "Run: pip install playwright  &&  playwright install chromium"
    )

# Annotations only — `from __future__ import annotations` above makes every one
# of them a string, so these names are never looked up at runtime and cost
# nothing outside a type checker.
if TYPE_CHECKING:
    from playwright.async_api import BrowserContext, Page, Playwright

# WHY THIS FILE DOES NOT USE core/lazyimport.py's LazyModule LIKE THE OTHERS
#     Every other deferral in this project stands a proxy in for a whole module,
#     because the call sites say `pyautogui.press(...)` and a proxy answers that
#     the same way the module would. What this file needs are two SYMBOLS out of
#     a module: a factory function, and an exception class used in `except`.
#
#     `except` will not take a proxy. It requires a real class inheriting from
#     BaseException, checked by the interpreter at the moment the exception is
#     raised, and a LazyModule there raises TypeError instead of catching
#     anything — the original error then disappears underneath a complaint about
#     the except clause. So these two are bound as real globals instead.
#
# PlaywrightTimeout starts as a private class that is never raised, so an
# `except PlaywrightTimeout:` somehow reached before a session exists catches
# nothing rather than failing that same way.
class _PlaywrightNotLoaded(Exception):
    """Placeholder exception — declared so `except` clauses stay valid, and
    deliberately never raised anywhere."""


async_playwright = None
PlaywrightTimeout: type[BaseException] = _PlaywrightNotLoaded


def _load_playwright() -> None:
    """Import playwright and bind the two runtime symbols. Idempotent."""
    global async_playwright, PlaywrightTimeout
    if async_playwright is not None:
        return
    from playwright.async_api import (          # noqa: PLC0415 — deliberate
        async_playwright as _ap,
        TimeoutError as _timeout,
    )
    async_playwright = _ap
    PlaywrightTimeout = _timeout


_OS = platform.system()   # "Windows" | "Darwin" | "Linux"

def _normalize_url(url: str) -> str:
    """
    Bare words like "instagram" → "https://instagram.com"
    Domains like "instagram.com" → "https://instagram.com"
    Full URLs pass through unchanged.
    """
    url = url.strip()
    # Trailing sentence punctuation is never part of an address, and it arrives
    # more often than anyone would guess: a name lifted out of a sentence brings
    # the full stop with it, and youtube.com/@name./videos opens an error page
    # that looks like a page. Stripping it costs nothing and is true of every
    # site in every language.
    url = url.rstrip(".,;:!?'\"")
    if not url:
        return "about:blank"
    if "://" in url:
        return url
    # No dot at all → assume .com  (e.g. "instagram" → "instagram.com")
    if "." not in url:
        url = url + ".com"
    return "https://" + url


def _user_agent() -> str:
    if _OS == "Windows":
        return (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        )
    if _OS == "Darwin":
        return (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        )
    return (
        "Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )


def _real_profile_dir(browser: str) -> str:
    home  = Path.home()
    local = os.environ.get("LOCALAPPDATA", "")
    roam  = os.environ.get("APPDATA", "")

    candidates: list[Path] = []

    if _OS == "Windows":
        m = {
            "chrome":   [Path(local) / "Google"          / "Chrome"          / "User Data"],
            "edge":     [Path(local) / "Microsoft"        / "Edge"            / "User Data"],
            "brave":    [Path(local) / "BraveSoftware"    / "Brave-Browser"   / "User Data"],
            "vivaldi":  [Path(local) / "Vivaldi"          / "User Data"],
            "opera":    [Path(roam)  / "Opera Software"   / "Opera Stable",
                         Path(local) / "Opera Software"   / "Opera Stable"],
            "operagx":  [Path(roam)  / "Opera Software"   / "Opera GX Stable",
                         Path(local) / "Opera Software"   / "Opera GX Stable"],
        }
        candidates = m.get(browser, [])

    elif _OS == "Darwin":
        lib = home / "Library" / "Application Support"
        m = {
            "chrome":   [lib / "Google"             / "Chrome"],
            "edge":     [lib / "Microsoft Edge"],
            "brave":    [lib / "BraveSoftware"       / "Brave-Browser"],
            "vivaldi":  [lib / "Vivaldi"],
            "opera":    [lib / "com.operasoftware.Opera"],
            "operagx":  [lib / "com.operasoftware.OperaGX"],
        }
        candidates = m.get(browser, [])

    elif _OS == "Linux":
        cfg = home / ".config"
        m = {
            "chrome":   [cfg / "google-chrome", cfg / "chromium"],
            "edge":     [cfg / "microsoft-edge"],
            "brave":    [cfg / "BraveSoftware" / "Brave-Browser"],
            "vivaldi":  [cfg / "vivaldi"],
            "opera":    [cfg / "opera"],
            "operagx":  [cfg / "opera-gx"],
        }
        candidates = m.get(browser, [])

    for p in candidates:
        if p.exists():
            print(f"[Browser] ✅ Real profile found for {browser}: {p}")
            return str(p)

    fallback = home / ".jarvis_profiles" / browser
    fallback.mkdir(parents=True, exist_ok=True)
    print(f"[Browser] ⚠️  Real profile not found for {browser}, using: {fallback}")
    return str(fallback)

def _firefox_profile_dir() -> Optional[str]:
    home = Path.home()

    if _OS == "Windows":
        base = Path(os.environ.get("APPDATA", "")) / "Mozilla" / "Firefox"
    elif _OS == "Darwin":
        base = home / "Library" / "Application Support" / "Firefox"
    else:
        base = home / ".mozilla" / "firefox"

    ini = base / "profiles.ini"
    if not ini.exists():
        return None

    current: dict[str, str] = {}
    default_path: Optional[str] = None

    for line in ini.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if line.startswith("["):
            p = current.get("Path", "")
            if p and current.get("Default") == "1":
                is_rel = current.get("IsRelative", "1") == "1"
                default_path = str(base / p) if is_rel else p
            current = {}
        elif "=" in line:
            k, _, v = line.partition("=")
            current[k.strip()] = v.strip()

    p = current.get("Path", "")
    if p and current.get("Default") == "1":
        is_rel = current.get("IsRelative", "1") == "1"
        default_path = str(base / p) if is_rel else p

    if default_path and Path(default_path).exists():
        print(f"[Browser] Firefox real profile: {default_path}")
        return default_path
    return None

def _find_opera_windows() -> Optional[str]:
    local  = os.environ.get("LOCALAPPDATA", "")
    prog   = os.environ.get("PROGRAMFILES", "")
    prog86 = os.environ.get("PROGRAMFILES(X86)", "")

    candidates = [
        Path(local)  / "Programs" / "Opera"    / "opera.exe",
        Path(local)  / "Programs" / "Opera GX" / "opera.exe",
        Path(prog)   / "Opera"    / "opera.exe",
        Path(prog86) / "Opera"    / "opera.exe",
    ]
    for p in candidates:
        if p.exists():
            print(f"[Browser] Opera found at: {p}")
            return str(p)

    try:
        import winreg
        keys = [
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\opera.exe",
            r"SOFTWARE\Clients\StartMenuInternet\OperaStable\shell\open\command",
            r"SOFTWARE\Clients\StartMenuInternet\OperaGXStable\shell\open\command",
            r"SOFTWARE\Clients\StartMenuInternet\opera\shell\open\command",
        ]
        for key_path in keys:
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    k   = winreg.OpenKey(hive, key_path)
                    val = winreg.QueryValue(k, None)
                    winreg.CloseKey(k)
                    exe = val.strip().strip('"').split('"')[0].split(" --")[0].strip()
                    if exe and Path(exe).exists():
                        print(f"[Browser] Opera found via registry: {exe}")
                        return exe
                except Exception:
                    continue
    except Exception:
        pass

    return shutil.which("opera") or None

def _find_exe_windows(prog_name: str) -> Optional[str]:
    try:
        import winreg
        paths_to_try = [
            rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{prog_name}.exe",
            rf"SOFTWARE\Clients\StartMenuInternet\{prog_name}\shell\open\command",
        ]
        for key_path in paths_to_try:
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    k   = winreg.OpenKey(hive, key_path)
                    val = winreg.QueryValue(k, None)
                    winreg.CloseKey(k)
                    exe = val.strip().strip('"').split('"')[0].split(" --")[0].strip()
                    if exe and Path(exe).exists():
                        return exe
                except Exception:
                    continue
    except Exception:
        pass
    return None

_BROWSER_SPECS: dict[str, dict] = {
    "Windows": {
        "chrome":   {"engine": "chromium", "channel": "chrome",  "bins": []},
        "edge":     {"engine": "chromium", "channel": "msedge",  "bins": []},
        "firefox":  {"engine": "firefox",  "channel": None,      "bins": ["firefox.exe"]},
        "opera":    {"engine": "chromium", "channel": None,      "bins": ["opera.exe"],  "special": "opera_windows"},
        "operagx":  {"engine": "chromium", "channel": None,      "bins": [],             "special": "opera_windows"},
        "brave":    {"engine": "chromium", "channel": None,      "bins": ["brave.exe"]},
        "vivaldi":  {"engine": "chromium", "channel": None,      "bins": ["vivaldi.exe"]},
        "safari":   None,
    },
    "Darwin": {
        "chrome":   {"engine": "chromium", "channel": "chrome",  "bins": []},
        "edge":     {"engine": "chromium", "channel": "msedge",  "bins": ["microsoft-edge"]},
        "firefox":  {"engine": "firefox",  "channel": None,      "bins": ["firefox"]},
        "opera":    {"engine": "chromium", "channel": None,      "bins": ["opera"]},
        "operagx":  {"engine": "chromium", "channel": None,      "bins": ["opera"]},
        "brave":    {"engine": "chromium", "channel": None,      "bins": ["brave browser", "brave"]},
        "vivaldi":  {"engine": "chromium", "channel": None,      "bins": ["vivaldi"]},
        "safari":   {"engine": "webkit",   "channel": None,      "bins": []},
    },
    "Linux": {
        "chrome":   {"engine": "chromium", "channel": None,
                     "bins": ["google-chrome", "google-chrome-stable", "chromium-browser", "chromium"]},
        "edge":     {"engine": "chromium", "channel": None,
                     "bins": ["microsoft-edge", "microsoft-edge-stable"]},
        "firefox":  {"engine": "firefox",  "channel": None, "bins": ["firefox"]},
        "opera":    {"engine": "chromium", "channel": None, "bins": ["opera", "opera-stable"]},
        "operagx":  {"engine": "chromium", "channel": None, "bins": ["opera", "opera-stable"]},
        "brave":    {"engine": "chromium", "channel": None, "bins": ["brave-browser", "brave"]},
        "vivaldi":  {"engine": "chromium", "channel": None, "bins": ["vivaldi-stable", "vivaldi"]},
        "safari":   None,
    },
}

_ALIASES: dict[str, str] = {
    "google chrome":   "chrome",
    "google-chrome":   "chrome",
    "microsoft edge":  "edge",
    "ms edge":         "edge",
    "msedge":          "edge",
    "mozilla firefox": "firefox",
    "opera gx":        "operagx",
    "opera_gx":        "operagx",
}


def _resolve_browser(name: str) -> dict | None:
    name   = _ALIASES.get(name.lower().strip(), name.lower().strip())
    os_map = _BROWSER_SPECS.get(_OS, {})
    spec   = os_map.get(name)
    if spec is None:
        return None

    engine  = spec["engine"]
    channel = spec.get("channel")
    bins    = spec.get("bins", [])
    exe     = None

    if spec.get("special") == "opera_windows":
        exe = _find_opera_windows()
        if not exe:
            print(f"[Browser] ⚠️  Opera executable not found on Windows.")
        return {"engine": engine, "exe": exe, "channel": channel}

    for b in bins:
        found = shutil.which(b)
        if found:
            exe = found
            break

    if not exe and _OS == "Darwin":
        app_names = {
            "chrome":  ["Google Chrome.app"],
            "edge":    ["Microsoft Edge.app"],
            "firefox": ["Firefox.app"],
            "opera":   ["Opera.app", "Opera GX.app"],
            "brave":   ["Brave Browser.app"],
            "vivaldi": ["Vivaldi.app"],
        }
        for app in app_names.get(name, []):
            app_dir = Path("/Applications") / app / "Contents" / "MacOS"
            if app_dir.exists():
                found_bins = list(app_dir.iterdir())
                if found_bins:
                    exe = str(found_bins[0])
                    break

    if not exe and _OS == "Windows" and not channel:
        exe = _find_exe_windows(name)

    return {"engine": engine, "exe": exe, "channel": channel}


def _detect_default_browser() -> str:
    try:
        if _OS == "Windows":
            import winreg
            k = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\Shell\Associations"
                r"\UrlAssociations\http\UserChoice",
            )
            prog_id = winreg.QueryValueEx(k, "ProgId")[0].lower()
            winreg.CloseKey(k)
            for kw in ("edge", "firefox", "opera", "brave", "vivaldi", "chrome"):
                if kw in prog_id:
                    return kw
        elif _OS == "Darwin":
            out = subprocess.run(
                ["defaults", "read",
                 "com.apple.LaunchServices/com.apple.launchservices.secure",
                 "LSHandlers"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
            ).stdout.lower()
            for kw in ("firefox", "opera", "brave", "vivaldi", "safari", "chrome", "edge"):
                if kw in out:
                    return kw
        elif _OS == "Linux":
            out = subprocess.run(
                ["xdg-settings", "get", "default-web-browser"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
            ).stdout.lower()
            for kw in ("firefox", "opera", "brave", "vivaldi", "chrome", "edge"):
                if kw in out:
                    return kw
    except Exception:
        pass
    return "chrome"


_SEARCH_ENGINES: dict[str, str] = {
    "google":     "https://www.google.com/search?q=",
    "bing":       "https://www.bing.com/search?q=",
    "duckduckgo": "https://duckduckgo.com/?q=",
    "yandex":     "https://yandex.com/search/?text=",
}

_MAC_APP_NAMES: dict[str, str] = {
    "chrome":  "Google Chrome",
    "edge":    "Microsoft Edge",
    "firefox": "Firefox",
    "opera":   "Opera",
    "operagx": "Opera GX",
    "brave":   "Brave Browser",
    "vivaldi": "Vivaldi",
    "safari":  "Safari",
}

# Windows registry lookup names for browsers whose spec has no explicit binary
_WIN_EXE_HINTS: dict[str, str] = {"chrome": "chrome", "edge": "msedge"}


# Chromium builds the accessibility tree for a PAGE only when it believes
# something is listening. Nothing an outside program can do convinces it — both
# a UIA walk and a WM_GETOBJECT probe were tried against a running browser and
# returned the same empty panes.
#
# But the browser we START is ours to configure, and one flag changes the whole
# picture. Measured on Edge, same page, same profile:
#
#     plain                                21 elements, page text: 4
#     --force-renderer-accessibility       25 elements, page text: 7,
#                                          including a clickable link
#
# That is the difference between a page the assistant can read and click by
# name, in the user's OWN signed-in browser, and one it has to guess at from a
# screenshot or drive from a second window where nobody is logged in.
#
# It applies only when this launches the browser. A browser already running
# ignores the flag and simply takes the URL, which is correct: we are not
# restarting somebody's browser to gain a feature.
_CHROMIUM_FAMILY = frozenset({"chrome", "edge", "opera", "operagx", "brave",
                              "vivaldi"})


def _launch_flags(name: str) -> list[str]:
    return (["--force-renderer-accessibility"]
            if name in _CHROMIUM_FAMILY else [])


def _native_outcome(name: str, url: str) -> str:
    """What a native launch actually established, as opposed to what it asked for.

    THIS RETURNED A SENTENCE SAYING "Opened", AND IT WAS NOT TRUE ENOUGH
        Handing a URL to a browser executable proves one thing: the executable
        started. It proves nothing about the page. The address may 404, redirect
        to a sign-in wall, or - the case that exposed this - be an address the
        model invented because it did not know the real one.

        Asked to open a user's own YouTube channel, the model guessed a path
        that does not exist. The browser opened it, this function answered
        "Opened in operagx: <that address>", and the assistant reported the
        channel as open while the screen showed an error page. A bare success
        sentence is exactly the invitation to invent the rest that the rest of
        this project spent a release removing.

    The browser itself CAN be confirmed, cheaply, from the process table, so
    that part is reported as fact and the page is reported as unconfirmed. Two
    different things, said separately, which is the whole point of the outcome
    vocabulary.
    """
    running = bool(appidentity.running(name))
    if not url:
        if running:
            return outcome.done("browser_control", browser=name, opened=True,
                                verified=True)
        return outcome.unverified(
            "browser_control",
            "the browser was launched but has not appeared in the process list "
            "yet", browser=name)
    return outcome.unverified(
        "browser_control",
        "the address was handed to the browser, which does not report back - "
        "whether the page actually loaded, redirected or does not exist is NOT "
        "known, so it must not be described as open",
        browser=name, url=url, browser_running=running)


def _open_native(url: str, browser_name: Optional[str]) -> str:
    """
    Opens the user's REAL browser normally — with their own profile,
    logged-in accounts and extensions. No automation attaches, so an
    about:blank tab or a blank profile NEVER shows up.
    If url is empty the browser starts with no URL (its own start page /
    session restore) — exactly as if the user had opened it themselves.
    Works on all three of Windows / macOS / Linux.
    """
    url = _normalize_url(url) if url and url.strip() else ""
    if url == "about:blank":
        url = ""

    name = None
    if browser_name:
        name = _ALIASES.get(browser_name.lower().strip(), browser_name.lower().strip())
    elif not url:
        # No URL → only a window will open; needs the default browser's exe
        name = _detect_default_browser()

    # Specific browser → launch its own executable, exactly like the user would.
    if name:
        if _OS == "Darwin":
            app = _MAC_APP_NAMES.get(name)
            if app:
                cmd = ["open", "-a", app] + ([url] if url else [])
                try:
                    subprocess.run(cmd, check=True, timeout=10)
                    return _native_outcome(name, url)
                except Exception as e:
                    print(f"[Browser] 'open -a {app}' failed ({e}), trying binary…")

        spec = _resolve_browser(name)
        exe  = spec.get("exe") if spec else None
        if not exe and _OS == "Windows":
            if name in ("opera", "operagx"):
                exe = _find_opera_windows()
            else:
                exe = _find_exe_windows(_WIN_EXE_HINTS.get(name, name))
        if exe:
            try:
                subprocess.Popen(
                    [exe] + _launch_flags(name) + ([url] if url else []),
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                return _native_outcome(name, url)
            except Exception as e:
                print(f"[Browser] Native launch failed for {name}: {e}")
        print(f"[Browser] '{name}' not found — falling back to default browser.")

    if not url:
        return outcome.failed(
            "browser_control",
            "no browser was found and no address was given to open")

    # Default browser via the OS — exactly like the user clicking a link.
    try:
        if _OS == "Windows":
            os.startfile(url)                       # ShellExecute → default browser
        elif _OS == "Darwin":
            subprocess.run(["open", url], check=True, timeout=10)
        else:
            subprocess.Popen(
                ["xdg-open", url],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        # HANDED TO THE OPERATING SYSTEM, NOT CONFIRMED.
        #
        # os.startfile / open / xdg-open all return as soon as the request is
        # accepted. None of them waits for a browser, and none reports whether
        # the page loaded — the same gap that made open_app say "Opened
        # Spotify." off the back of a shell starting. Unlike the playwright
        # path above there is no page object here to read a url from, so this
        # says what it actually knows.
        return outcome.unverified(
            "browser_control",
            "the address was handed to the system's default browser, which "
            "does not report back - the page is not confirmed open",
            url=url)
    except Exception:
        try:
            if webbrowser.open(url):
                return outcome.unverified(
                    "browser_control",
                    "the address was handed to the default browser, which does "
                    "not report back - the page is not confirmed open",
                    url=url)
        except Exception:
            pass
        return outcome.failed(
            "browser_control",
            "no browser on this system could be opened", url=url)


class _BrowserSession:
    """
    A full session for one browser instance.
    All browsers open on the real profile via launch_persistent_context.
    """

    def __init__(self, browser_name: str):
        self.browser_name = browser_name
        self._spec        = _resolve_browser(browser_name)

        self._loop:    asyncio.AbstractEventLoop | None = None
        self._thread:  threading.Thread | None          = None
        self._ready    = threading.Event()

        self._pw:      Playwright     | None = None
        self._context: BrowserContext | None = None
        self._page:    Page           | None = None
        # "real" when the user's own browser profile was opened, "separate"
        # when their browser was already running and a private automation
        # profile had to be used instead. The difference is every sign-in they
        # have, so it is reported rather than only printed.
        self.profile_kind: str = ""

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(
            target=self._run_loop,
            daemon=True,
            name=f"BrowserThread-{self.browser_name}",
        )
        self._thread.start()
        self._ready.wait(timeout=20)

    def _run_loop(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._loop.run_until_complete(self._async_init())
        self._ready.set()
        self._loop.run_forever()

    async def _async_init(self):
        # The one door into a live session: nothing in this class reaches
        # async_playwright or PlaywrightTimeout without coming through here
        # first, so binding them at this point is enough for the whole file.
        _load_playwright()
        self._pw = await async_playwright().start()

    def run(self, coro, timeout: int = 60) -> str:
        if not self._loop:
            raise RuntimeError(f"Session for '{self.browser_name}' not started.")
        future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return future.result(timeout=timeout)

    def close(self):
        if self._loop:
            asyncio.run_coroutine_threadsafe(self._async_close(), self._loop).result(10)

    def close_hard(self):
        """CLOSEALL17: really quit the CDP-attached Chrome (the assistant's own
        profile), then detach. Used only by close / close_all."""
        if self._loop and getattr(self, "_cdp", False):
            try:
                asyncio.run_coroutine_threadsafe(self._async_quit_browser(), self._loop).result(10)
            except Exception as e:
                print(f"[Browser] could not quit the browser: {e}")
        self.close()

    async def _async_quit_browser(self):
        ctx = self._context
        br = ctx.browser if ctx else None
        if br is None:
            return
        cdp = await br.new_browser_cdp_session()
        try:
            await cdp.send("Browser.close")
        except Exception:
            pass  # the connection drops as Chrome exits

    async def _async_close(self):
        if self._context and not getattr(self, "_cdp", False):  # CDP9: leave attached Chrome open
            try:
                await self._context.close()
            except Exception:
                pass
        if self._pw:
            try:
                await self._pw.stop()
            except Exception:
                pass
        self._context = self._page = None

    async def _adopt_page(self) -> Page:
        page = await self._adopt_page_one()
        try:
            self._track_tabs()  # TABS16
        except Exception as e:
            print(f"[Browser] tab tracking not started: {e}")
        return page

    async def _adopt_page_one(self) -> Page:
        """
        launch_persistent_context already opens a starting tab.
        Instead of opening a new blank tab (about:blank), it adopts that tab —
        so the user never sees an extra blank tab.
        """
        await asyncio.sleep(0.3)
        pages = self._context.pages
        return pages[0] if pages else await self._context.new_page()

    async def _launch(self):
        """
        Launches the browser with the real user profile.
        Does nothing if the context is already open.
        """
        if self._context is not None:
            return

        if self._spec is None:
            raise RuntimeError(
                f"'{self.browser_name}' bu platformda ({_OS}) desteklenmiyor."
            )

        engine_name = self._spec["engine"]
        exe         = self._spec["exe"]
        channel     = self._spec["channel"]
        engine_obj  = getattr(self._pw, engine_name)

        if engine_name == "firefox":
            profile = _firefox_profile_dir() or str(
                Path.home() / ".jarvis_profiles" / "firefox"
            )
            kwargs: dict = {
                "headless":    False,
                "slow_mo":     0,
                "viewport":    None,
                "no_viewport": True,
                "timeout":     25_000,
            }
            if exe:
                kwargs["executable_path"] = exe
            try:
                self._context = await engine_obj.launch_persistent_context(profile, **kwargs)
            except Exception as e:
                print(f"[Browser] Firefox real profile failed ({e}), using JARVIS profile")
                jarvis = str(Path.home() / ".jarvis_profiles" / "firefox_jarvis")
                Path(jarvis).mkdir(parents=True, exist_ok=True)
                self._context = await engine_obj.launch_persistent_context(jarvis, **kwargs)

            self._page = await self._adopt_page()
            print(f"[Browser] ✅ Firefox launched")
            return

        if engine_name == "webkit":
            safari_profile = str(Path.home() / ".jarvis_profiles" / "safari")
            Path(safari_profile).mkdir(parents=True, exist_ok=True)
            kwargs = {
                "headless":    False,
                "slow_mo":     0,
                "viewport":    None,
                "no_viewport": True,
                "timeout":     25_000,
            }
            self._context = await engine_obj.launch_persistent_context(safari_profile, **kwargs)
            self._page = await self._adopt_page()
            print(f"[Browser] ✅ Safari launched")
            return

        # CDP9: open the browser like a normal program and attach to it over CDP
        try:
            import urllib.request
            _name = self.browser_name
            _port = 9222 + (sum(ord(c) for c in str(_name)) % 50)
            _url = f"http://127.0.0.1:{_port}"

            def _alive():
                try:
                    urllib.request.urlopen(_url + "/json/version", timeout=0.7).read()
                    return True
                except Exception:
                    return False

            if not await asyncio.to_thread(_alive):
                _exe = exe
                if not _exe:
                    try:
                        _exe = _find_exe_windows(_WIN_EXE_HINTS.get(_name, _name))
                    except Exception:
                        _exe = None
                if not _exe and _OS == "Windows" and "chrome" in str(_name).lower():
                    for _env in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
                        _base = os.environ.get(_env)
                        if not _base:
                            continue
                        _c = os.path.join(_base, "Google", "Chrome", "Application", "chrome.exe")
                        if os.path.exists(_c):
                            _exe = _c
                            break
                if not _exe:
                    raise RuntimeError("browser executable not found")
                _prof = Path.home() / ".jarvis_profiles" / f"{_name}_cdp"
                _prof.mkdir(parents=True, exist_ok=True)
                _flags = (0x00000008 | 0x00000200) if _OS == "Windows" else 0
                subprocess.Popen(
                    [_exe,
                     f"--remote-debugging-port={_port}",
                     f"--user-data-dir={_prof}",
                     "--no-first-run",
                     "--no-default-browser-check",
                     "--start-maximized"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL, creationflags=_flags, close_fds=True,
                )
                for _ in range(40):
                    await asyncio.sleep(0.4)
                    if await asyncio.to_thread(_alive):
                        break
                else:
                    raise RuntimeError("debug port did not respond")

            _browser = await engine_obj.connect_over_cdp(_url)
            self._context = _browser.contexts[0] if _browser.contexts else await _browser.new_context()
            self._page = await self._adopt_page()
            self._cdp = True
            self.profile_kind = "cdp"  # CDPKIND10: Jarvis profile with sign-in, not a degraded fallback
            print(f"[Browser] Attached via CDP on port {_port} (Chrome stays open when Jarvis closes)")
            return
        except Exception as e:
            print(f"[Browser] CDP attach failed ({e}), using the normal launch")
            self._context = None
            self._cdp = False

        profile = _real_profile_dir(self.browser_name)

        kwargs = {
            "headless":    False,
            "slow_mo":     0,
            "viewport":    None,
            "no_viewport": True,
            "timeout":     25_000,
            "args": [
                "--start-maximized",
                "--disable-blink-features=AutomationControlled",
                "--no-first-run",
                "--disable-default-apps",
                "--no-default-browser-check",
            ],
        }

        if exe:
            kwargs["executable_path"] = exe
        elif channel:
            kwargs["channel"] = channel

        label = (
            f"{self.browser_name}"
            + (f"/{channel}" if channel else "")
            + (f" @ {exe}" if exe else "")
        )

        # ASK FIRST, INSTEAD OF WAITING 25 SECONDS TO BE TOLD.
        #
        # A Chromium profile can only be open once. If the user already has the
        # browser running — which is the normal state of a browser — then
        # launch_persistent_context on their real profile cannot succeed, and
        # the way it fails is by sitting on the timeout above before raising.
        # Every "open this page" then cost twenty-five seconds of nothing
        # before the fallback even started, and the fallback is a profile with
        # none of their sign-ins in it.
        #
        # Whether the browser is running is a question the process table
        # answers in milliseconds, and core/appidentity was already built to
        # ask it. Knowing up front turns a long silence into an immediate,
        # explainable outcome.
        already = appidentity.running(self.browser_name)
        if already:
            print(f"[Browser] {self.browser_name} is already running "
                  f"({len(already)} processes) — its profile is locked, so the "
                  f"separate automation profile will be used.")
        else:
            try:
                self._context = await engine_obj.launch_persistent_context(profile, **kwargs)
                self._page = await self._adopt_page()
                self.profile_kind = "real"
                print(f"[Browser] ✅ Launched [{label}] profile={profile}")
                return
            except Exception as e:
                print(f"[Browser] ⚠️  Real profile failed for {label}: {e}")

        # The real profile could not be opened (browser already open / locked
        # profile / newer Chrome versions block the real profile under
        # automation). Fall back to a persistent JARVIS automation profile —
        # accounts logged in here once stay logged in on later sessions too.
        jarvis_profile = str(Path.home() / ".jarvis_profiles" / self.browser_name)
        Path(jarvis_profile).mkdir(parents=True, exist_ok=True)
        print(f"[Browser] Retrying with JARVIS profile: {jarvis_profile}")

        try:
            self._context = await engine_obj.launch_persistent_context(jarvis_profile, **kwargs)
            self._page = await self._adopt_page()
            self.profile_kind = "separate"
            print(f"[Browser] ✅ Launched [{label}] with JARVIS profile "
                  f"(sign-ins persist across sessions)")
        except Exception as e2:
            raise RuntimeError(f"Could not launch {self.browser_name}: {e2}") from e2


    async def _get_page(self) -> Page:
        await self._launch()
        # If somehow page got closed, open a fresh one
        if self._page is None or self._page.is_closed():
            self._page = await self._context.new_page()
            await asyncio.sleep(0.2)
        return self._page

    async def go_to(self, url: str) -> str:

        url      = _normalize_url(url)
        page     = await self._get_page()
        prev_url = page.url

        async def _do_goto(p: Page) -> str:
            """Attempt navigation and return the resulting URL (may still be blank)."""
            try:
                await p.goto(url, wait_until="domcontentloaded", timeout=30_000)
                await asyncio.sleep(0.3)
            except PlaywrightTimeout:
                pass   # page may have partially loaded — check URL below
            except Exception as e:
                print(f"[Browser] goto exception (non-fatal): {e}")
            return p.url

        result_url = await _do_goto(page)

        if result_url in ("about:blank", "", None, prev_url) and prev_url in ("about:blank", "", None):
            print(f"[Browser] Still blank after goto — retrying on new tab: {url}")
            try:
                new_page   = await self._context.new_page()
                self._page = new_page
                result_url = await _do_goto(new_page)
            except Exception as e:
                print(f"[Browser] New-tab retry failed: {e}")

        if result_url and result_url not in ("about:blank", "", None):
            # Verified, and cheaply: this is the page's OWN url read back after
            # navigation, not the one we asked for. A redirect, a login wall or
            # a captive portal all show up here as a different address, which
            # is exactly what the user needs to hear about.
            #
            # The profile is reported for the same reason. When the user's
            # browser was already running its profile is locked, so the page
            # opens in a separate one where they are signed in to nothing —
            # and a Gmail that asks them to log in looks like a broken
            # assistant unless somebody says why.
            if self.profile_kind == "separate":
                return outcome.unverified(
                    "browser_control",
                    f"the page opened at {result_url}, but "
                    f"{self.browser_name} was already running so its profile "
                    f"was locked - this window uses a separate profile where "
                    f"the user is NOT signed in to anything. Closing "
                    f"{self.browser_name} first would let their own profile be "
                    f"used",
                    opened=result_url, profile="separate")
            return outcome.done("browser_control", opened=result_url,
                                profile=self.profile_kind or "real",
                                verified=True)
        return outcome.failed(
            "browser_control",
            "the page stayed blank - the address may be wrong, or the site may "
            "not have answered", url=url)

    async def search(self, query: str, engine: str = "google") -> str:
        base = _SEARCH_ENGINES.get(engine.lower(), _SEARCH_ENGINES["google"])
        return await self.go_to(base + query.replace(" ", "+"))

    async def click(self, selector: str = None, text: str = None) -> str:
        page = await self._get_page()
        try:
            if text:
                await page.get_by_text(text, exact=False).first.click(timeout=8_000)
                return f"Clicked text: '{text}'"
            if selector:
                await page.click(selector, timeout=8_000)
                return f"Clicked selector: {selector}"
            return outcome.failed("browser_control",
                                  "no element was named to click")
        except PlaywrightTimeout:
            return outcome.failed(
                "browser_control",
                "no element matching that appeared on the page in time",
                selector=selector or text)
        except Exception as e:
            return f"Click error: {e}"

    async def type_text(self, selector: str = None, text: str = "",
                        clear_first: bool = True) -> str:
        page = await self._get_page()
        try:
            el = page.locator(selector).first if selector else page.locator(":focus")
            if clear_first:
                await el.clear()
            await el.type(text, delay=50)
            # playwright raises when the field is not there, so reaching this
            # line means the text went into a real input.
            return outcome.done("browser_control", typed=True, verified=True)
        except Exception as e:
            return f"Type error: {e}"

    async def scroll(self, direction: str = "down", amount: int = 500) -> str:
        page = await self._get_page()
        try:
            y = amount if direction == "down" else -amount
            await page.mouse.wheel(0, y)
            return f"Scrolled {direction}."
        except Exception as e:
            return f"Scroll error: {e}"

    async def press(self, key: str) -> str:
        page = await self._get_page()
        try:
            await page.keyboard.press(key)
            return f"Pressed: {key}"
        except Exception as e:
            return f"Key error: {e}"

    async def get_text(self) -> str:
        page = await self._get_page()
        try:
            text = await page.inner_text("body")
            return text[:4_000]
        except Exception as e:
            return f"Could not get page text: {e}"

    async def get_url(self) -> str:
        page = await self._get_page()
        return page.url

    async def fill_form(self, fields: dict) -> str:
        page    = await self._get_page()
        results = []
        for selector, value in fields.items():
            try:
                el = page.locator(selector).first
                await el.clear()
                await el.type(str(value), delay=40)
                results.append(f"✓ {selector}")
            except Exception as e:
                results.append(f"✗ {selector}: {e}")
        return "Form filled: " + ", ".join(results)

    async def _smart_click_one(self, description: str) -> str:
        page = await self._get_page()
        for role in ("button", "link", "searchbox", "textbox", "menuitem", "tab"):
            try:
                loc = page.get_by_role(role, name=description)
                if await loc.count() > 0:
                    await loc.first.click(timeout=5_000)
                    return f"Clicked ({role}): '{description}'"
            except Exception:
                pass
        for attempt in (
            lambda: page.get_by_text(description, exact=False).first.click(timeout=1_500),
            lambda: page.get_by_placeholder(description, exact=False).first.click(timeout=1_500),
            lambda: page.locator(
                f'[alt*="{description}" i],[title*="{description}" i],'
                f'[aria-label*="{description}" i]'
            ).first.click(timeout=1_500),
        ):
            try:
                await attempt()
                return f"Clicked: '{description}'"
            except Exception:
                pass
        return f"Could not find element: '{description}'"

    async def _smart_type_one(self, description: str, text: str) -> str:
        page = await self._get_page()
        candidates = [
            ("placeholder", page.get_by_placeholder(description, exact=False)),
            ("label",       page.get_by_label(description, exact=False)),
            ("role",        page.get_by_role("textbox", name=description)),
            ("searchbox",   page.get_by_role("searchbox")),
            ("combobox",    page.get_by_role("combobox", name=description)),
        ]
        for method, loc in candidates:
            try:
                el = loc.first
                if await el.count() == 0:
                    continue
                await el.clear()
                await el.type(text, delay=50)
                return f"Typed into ({method}): '{description}'"
            except Exception:
                continue
        return f"Could not find input: '{description}'"

    # LABELI18N7: equivalent button/field names as (es, en, pt)
    _LABELS = (
        ("redactar", "compose", "escrever"),
        ("enviar", "send", "enviar"),
        ("responder", "reply", "responder"),
        ("reenviar", "forward", "encaminhar"),
        ("buscar", "search", "pesquisar"),
        ("guardar", "save", "salvar"),
        ("cancelar", "cancel", "cancelar"),
        ("aceptar", "accept", "aceitar"),
        ("siguiente", "next", "seguinte"),
        ("anterior", "previous", "anterior"),
        ("descartar", "discard", "descartar"),
        ("borrador", "draft", "rascunho"),
        ("borradores", "drafts", "rascunhos"),
        ("bandeja de entrada", "inbox", "caixa de entrada"),
        ("enviados", "sent", "enviados"),
        ("archivar", "archive", "arquivar"),
        ("eliminar", "delete", "excluir"),
        ("configuracion", "settings", "configuracoes"),
        ("configuración", "settings", "configurações"),
        ("ajustes", "settings", "configurações"),
        ("iniciar sesion", "sign in", "entrar"),
        ("iniciar sesión", "sign in", "entrar"),
        ("cerrar sesion", "sign out", "sair"),
        ("cerrar sesión", "sign out", "sair"),
        ("asunto", "subject", "assunto"),
        ("para", "to", "para"),
        ("destinatarios", "recipients", "destinatarios"),
        ("adjuntar", "attach", "anexar"),
        ("compartir", "share", "compartilhar"),
        ("descargar", "download", "baixar"),
        ("abrir", "open", "abrir"),
        ("cerrar", "close", "fechar"),
    )

    async def _label_variants(self, page, description: str) -> list:
        """The requested label plus its es/en/pt equivalents, page language first."""
        d = (description or "").strip()
        key = d.lower()
        group = next((g for g in self._LABELS if key in g), None)
        if not group:
            return [d]
        try:
            lang = str(await page.evaluate("document.documentElement.lang || ''")).lower()[:2]
        except Exception:
            lang = ""
        first = {"es": 0, "en": 1, "pt": 2}.get(lang)
        out = []
        if first is not None:
            out.append(group[first])
        out.append(d)
        out.extend(group)
        seen, res = set(), []
        for x in out:
            if x.lower() not in seen:
                seen.add(x.lower())
                res.append(x)
        return res

    async def smart_click(self, description: str) -> str:
        page = await self._get_page()
        tried = []
        for term in await self._label_variants(page, description):
            res = await self._smart_click_one(term)
            if res.startswith("Clicked"):
                if term.lower() != (description or "").strip().lower():
                    res += f" (equivalent of '{description}')"
                return res
            tried.append(term)
        return f"Could not find element: '{description}' (tried: {', '.join(tried)})"

    async def smart_type(self, description: str, text: str) -> str:
        page = await self._get_page()
        tried = []
        for term in await self._label_variants(page, description):
            res = await self._smart_type_one(term, text)
            if res.startswith("Typed"):
                if term.lower() != (description or "").strip().lower():
                    res += f" (equivalent of '{description}')"
                return res
            tried.append(term)
        return f"Could not find input: '{description}' (tried: {', '.join(tried)})"

    # ADSKIP14: real (trusted) mouse click on the skip button, then verify
    _SKIP_SEL = ".ytp-skip-ad-button, .ytp-ad-skip-button, .ytp-ad-skip-button-modern, .ytp-ad-skip-button-container button"

    _AD_STATE_JS = """(sel) => {
  var pl = document.querySelector('.html5-video-player');
  var b = document.querySelector(sel);
  var vis = false;
  if (b) { var r = b.getBoundingClientRect(); vis = r.width > 0 && r.height > 0; }
  return {ad: !!(pl && pl.classList.contains('ad-showing')), btn: vis};
}"""

    async def _ad_state(self, p):
        try:
            return await p.evaluate(self._AD_STATE_JS, self._SKIP_SEL)
        except Exception:
            return {"ad": False, "btn": False}

    async def _click_skip(self, p) -> bool:
        """Real mouse click on the skip button. True if the ad is gone a second later."""
        try:
            box = await p.locator(self._SKIP_SEL).first.bounding_box(timeout=1500)
            if not box:
                return False
            await p.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        except Exception as e:
            print(f"[Browser] skip click failed: {e}")
            return False
        await asyncio.sleep(1.0)
        st = await self._ad_state(p)
        return not st["ad"]

    async def _ad_watch(self):
        while True:
            await asyncio.sleep(0.8)
            ctx = self._context
            if not ctx:
                continue
            for p in list(ctx.pages):
                try:
                    if p.is_closed() or "youtube.com" not in p.url:
                        continue
                    st = await self._ad_state(p)
                    if st["ad"] and st["btn"]:
                        ok = await self._click_skip(p)
                        print(f"[Browser] auto skip ad: {'ok' if ok else 'ad still showing'}")
                except Exception:
                    pass

    async def install_ad_skipper(self) -> None:
        """Start the background watcher that skips YouTube ads (once per session)."""
        await self._get_page()
        task = getattr(self, "_adwatch_task", None)
        if task is None or task.done():
            self._adwatch_task = asyncio.ensure_future(self._ad_watch())

    async def skip_ad(self) -> str:
        await self._get_page()
        ctx = self._context
        pages = [p for p in (ctx.pages if ctx else []) if not p.is_closed() and "youtube.com" in p.url]
        if not pages:
            return "No YouTube tab is open."
        seen_ad = False
        tried = False
        for p in pages:
            st = await self._ad_state(p)
            if not st["ad"]:
                continue
            seen_ad = True
            if not st["btn"]:
                continue
            tried = True
            if await self._click_skip(p):
                return "Ad skipped."
        if not seen_ad:
            return "No ad is playing."
        if not tried:
            return "An ad is playing but has no skip button yet; it is clicked automatically when it appears."
        return "I clicked the skip button but the ad is still showing."

    # TABS16: remember closed tabs, reopen them, and search the browsing history
    def _track_tabs(self):
        ctx = self._context
        if not ctx or getattr(self, "_tracked_ctx", None) is ctx:
            return
        self._tracked_ctx = ctx
        if not hasattr(self, "_closed_tabs"):
            self._closed_tabs = []
        self._tab_info = {}

        def skip(u):
            return (not u) or u.startswith(("about:", "chrome:", "devtools:"))

        def watch(p):
            try:
                self._tab_info[id(p)] = (p.url, "")
            except Exception:
                pass

            async def upd():
                try:
                    self._tab_info[id(p)] = (p.url, await p.title())
                except Exception:
                    pass

            def on_nav(frame, p=p):
                try:
                    if frame == p.main_frame and not skip(p.url):
                        old = self._tab_info.get(id(p), ("", ""))
                        self._tab_info[id(p)] = (p.url, old[1])
                except Exception:
                    pass

            def on_load(_=None):
                try:
                    asyncio.ensure_future(upd())
                except Exception:
                    pass

            def on_close(_=None, p=p):
                info = self._tab_info.pop(id(p), None)
                if info and not skip(info[0]):
                    self._closed_tabs.append(info)
                    del self._closed_tabs[:-20]

            p.on("framenavigated", on_nav)
            p.on("load", on_load)
            p.on("close", on_close)

        for p in list(ctx.pages):
            watch(p)
        ctx.on("page", watch)

    async def _history_rows(self, term: str, limit: int):
        import os
        import shutil as _sh
        import sqlite3
        import tempfile
        from pathlib import Path

        def work():
            prof = Path.home() / ".jarvis_profiles" / f"{self.browser_name}_cdp"
            src = prof / "Default" / "History"
            if not src.exists():
                return None
            tmp = tempfile.mkdtemp()
            dst = os.path.join(tmp, "History")
            _sh.copy2(str(src), dst)
            for suf in ("-wal", "-journal"):
                s = str(src) + suf
                if os.path.exists(s):
                    _sh.copy2(s, dst + suf)
            con = sqlite3.connect(dst)
            try:
                q = "SELECT url, title, last_visit_time FROM urls WHERE hidden = 0 AND url NOT LIKE 'chrome://%'"
                args = []
                for w in str(term or "").split():
                    q += " AND (title LIKE ? OR url LIKE ?)"
                    args += [f"%{w}%", f"%{w}%"]
                q += " ORDER BY last_visit_time DESC LIMIT ?"
                args.append(limit)
                return con.execute(q, args).fetchall()
            finally:
                con.close()
                _sh.rmtree(tmp, ignore_errors=True)

        return await asyncio.to_thread(work)

    async def history(self, term: str = "") -> str:
        """Most recent pages from the browsing history, optionally filtered by words."""
        from datetime import datetime, timedelta, timezone
        try:
            rows = await self._history_rows(term, 10)
        except Exception as e:
            return f"Could not read the history: {e}"
        if rows is None:
            return "There is no history yet in the assistant's browser."
        if not rows:
            return f"No pages in the history match '{term}'." if term else "The history is empty."
        lines = []
        for n, (url, title, ts) in enumerate(rows, 1):
            try:
                when = (datetime(1601, 1, 1) + timedelta(microseconds=ts)).replace(tzinfo=timezone.utc).astimezone().strftime("%d/%m %H:%M")
            except Exception:
                when = ""
            lines.append(f"{n}. {title or '(no title)'} - {url} ({when})")
        return "\n".join(lines)

    async def reopen_tab(self) -> str:
        """Reopen the most recently closed tab (or the latest page in the history)."""
        await self._get_page()
        self._track_tabs()
        stack = getattr(self, "_closed_tabs", [])
        if stack:
            url, title = stack.pop()
        else:
            rows = await self._history_rows("", 1)
            if not rows:
                return "There is no closed tab recorded and the history is empty."
            url, title = rows[0][0], rows[0][1]
        new = await self._context.new_page()
        self._page = new
        try:
            await new.goto(url, wait_until="domcontentloaded", timeout=30_000)
        except Exception:
            pass
        return f"Reopened: {title or url} - {new.url}"

    # HIST17: open the browser's own history page on screen
    async def open_history(self) -> str:
        await self._get_page()
        ctx = self._context
        new = await ctx.new_page()
        self._page = new
        try:
            await new.goto("chrome://history", timeout=15_000)
        except Exception as e:
            print(f"[Browser] open_history goto: {e}")
        try:
            await new.bring_to_front()
        except Exception:
            pass
        url = new.url or ""
        if url.startswith("chrome://history"):
            return f"History page opened: {url}"
        return f"Could not open the history page (the new tab is at '{url or 'blank'}')."

    async def new_tab(self, url: str = "") -> str:
        page = await self._get_page()
        ctx  = page.context
        new  = await ctx.new_page()
        self._page = new
        if url:
            return await self.go_to(url)
        return "New tab opened."

    async def close_tab(self) -> str:
        """CLOSETAB15: close the tab the user is looking at; never close the last tab (that would quit Chrome)."""
        ctx = self._context
        pages = [p for p in (ctx.pages if ctx else []) if not p.is_closed()]
        if not pages:
            return "No active tab to close."
        # CLOSETAB16: Playwright makes EVERY page report visible + focused, so the old
        # loop always picked the leftmost tab. Trust the focus check only when it points
        # at ONE page; otherwise use the tab last opened or switched to (self._page).
        visible = []
        focused = []
        for p in pages:
            try:
                vis, foc = await p.evaluate("[document.visibilityState, document.hasFocus()]")
            except Exception:
                continue
            if vis == "visible":
                visible.append(p)
                if foc:
                    focused.append(p)
        if len(focused) == 1:
            target = focused[0]
        elif len(visible) == 1:
            target = visible[0]
        elif self._page and not self._page.is_closed() and self._page in pages:
            target = self._page
        else:
            target = pages[-1]
        _idx = pages.index(target)
        if len(pages) <= 1:
            try:
                await target.goto("about:blank")
            except Exception:
                pass
            self._page = target
            return "That was the only tab, so I left it open (blank) so the browser does not close."
        try:
            title = await target.title()
        except Exception:
            title = ""
        await target.close()
        rest = [p for p in ctx.pages if not p.is_closed()]
        self._page = rest[min(_idx, len(rest) - 1)] if rest else None
        return f"Tab closed: {title or '(no title)'}"

    async def list_tabs(self) -> str:
        """Numbered list of the open tabs (title and URL)."""
        ctx = self._context
        pages = [p for p in (ctx.pages if ctx else []) if not p.is_closed()]
        if not pages:
            return "No open tabs."
        lines = []
        for n, p in enumerate(pages, 1):
            try:
                title = await p.title()
            except Exception:
                title = ""
            mark = "  (active)" if p is self._page else ""
            lines.append(f"{n}. {title or '(no title)'} - {p.url}{mark}")
        return "\n".join(lines)

    async def switch_tab(self, target: str = "") -> str:
        """Go to a tab by number (1 = leftmost) or by text in its title or URL."""
        ctx = self._context
        pages = [p for p in (ctx.pages if ctx else []) if not p.is_closed()]
        if not pages:
            return "No open tabs."
        target = str(target or "").strip()
        if not target:
            return "Say which tab: a number, or a word from its title or address."
        page = None
        if target.isdigit():
            n = int(target)
            if not 1 <= n <= len(pages):
                return f"There is no tab {n}; there are {len(pages)} open."
            page = pages[n - 1]
        else:
            t = target.lower()
            for p in pages:
                try:
                    title = await p.title()
                except Exception:
                    title = ""
                if t in title.lower() or t in p.url.lower():
                    page = p
                    break
            if page is None:
                return f"No open tab matches '{target}'."
        await page.bring_to_front()
        self._page = page
        try:
            title = await page.title()
        except Exception:
            title = ""
        return f"Switched to tab {pages.index(page) + 1}: {title or page.url}"

    async def zoom_tab(self, value: str = "") -> str:
        """ZOOMCSS6: page zoom via CSS. 'in', 'out', 'reset' or a percentage."""
        page = self._page or await self._get_page()
        v = str(value or "in").strip().lower().replace("%", "")
        levels = [25, 33, 50, 67, 75, 80, 90, 100, 110, 125, 150, 175, 200, 250, 300, 400, 500]

        async def _read():
            try:
                z = await page.evaluate("parseFloat(document.documentElement.style.zoom) || 1")
                return round(float(z) * 100)
            except Exception:
                return None

        cur = await _read()
        if cur is None:
            return "Could not read the page zoom (page not ready)."

        if v in ("in", "+", "up", "more", "mas"):
            target = next((l for l in levels if l > cur + 1), levels[-1])
        elif v in ("out", "-", "down", "less", "menos"):
            target = next((l for l in reversed(levels) if l < cur - 1), levels[0])
        elif v in ("reset", "0", "normal"):
            target = 100
        else:
            try:
                want = float(v)
            except ValueError:
                return "Say in, out, reset or a percentage."
            target = min(levels, key=lambda l: abs(l - want))

        await page.evaluate(
            "z => { document.documentElement.style.zoom = z;"
            " try { sessionStorage.setItem('__jzoom', z); } catch (e) {} }",
            str(target / 100),
        )

        if not getattr(self, "_zoom_hooked", False):
            try:
                await page.add_init_script(
                    "try { var z = sessionStorage.getItem('__jzoom');"
                    " if (z) { var f = function () { document.documentElement.style.zoom = z; };"
                    " f(); document.addEventListener('DOMContentLoaded', f); } } catch (e) {}"
                )
                self._zoom_hooked = True
            except Exception:
                pass

        after = await _read()
        if after == target:
            return f"Zoom {cur}% -> {after}%"
        return f"Zoom did NOT change (asked {target}%, page reports {after}%)."

    async def screenshot(self, path: str = None) -> str:
        page = await self._get_page()
        try:
            save_path = path or str(Path.home() / "Desktop" / "jarvis_screenshot.png")
            await page.screenshot(path=save_path, full_page=False)
            return f"Screenshot saved: {save_path}"
        except Exception as e:
            return f"Screenshot error: {e}"

    async def back(self) -> str:
        page = await self._get_page()
        try:
            await page.go_back(timeout=10_000)
            return f"Navigated back: {page.url}"
        except Exception as e:
            return f"Back error: {e}"

    async def forward(self) -> str:
        page = await self._get_page()
        try:
            await page.go_forward(timeout=10_000)
            return f"Navigated forward: {page.url}"
        except Exception as e:
            return f"Forward error: {e}"

    async def reload(self) -> str:
        page = await self._get_page()
        try:
            await page.reload(timeout=15_000)
            return f"Page reloaded: {page.url}"
        except Exception as e:
            return f"Reload error: {e}"

    async def close_browser(self) -> str:
        await self._async_close()
        return f"{self.browser_name} closed."

class _SessionRegistry:
    """Manages all active browser sessions."""

    def __init__(self):
        self._sessions:        dict[str, _BrowserSession] = {}
        self._active_browser:  str                        = ""
        self._lock             = threading.Lock()
        self._last_native_url: str                        = ""

    def has(self, browser_name: str | None = None) -> bool:
        """Is there an active automation session for this browser (or any)?"""
        with self._lock:
            if not browser_name:
                return bool(self._sessions)
            name = _ALIASES.get(browser_name.lower().strip(), browser_name.lower().strip())
            return name in self._sessions

    def note_native_url(self, url: str) -> None:
        self._last_native_url = url

    def pop_native_url(self) -> str:
        """Returns the last natively-opened URL once (consumed to avoid repeats)."""
        url, self._last_native_url = self._last_native_url, ""
        return url

    def _get_or_create(self, browser_name: str) -> _BrowserSession:
        with self._lock:
            if browser_name not in self._sessions:
                sess = _BrowserSession(browser_name)
                sess.start()
                self._sessions[browser_name] = sess
                print(f"[Registry] New session: {browser_name}")
            return self._sessions[browser_name]

    def get(self, browser_name: str | None = None) -> _BrowserSession:
        if not browser_name:
            browser_name = self._active_browser or _detect_default_browser()
        browser_name = _ALIASES.get(browser_name.lower().strip(), browser_name.lower().strip())
        sess = self._get_or_create(browser_name)
        self._active_browser = browser_name
        return sess

    def switch(self, browser_name: str) -> str:
        browser_name = _ALIASES.get(browser_name.lower().strip(), browser_name.lower().strip())
        self._get_or_create(browser_name)
        self._active_browser = browser_name
        return f"Active browser → {browser_name}"

    def close_one(self, browser_name: str) -> str:
        with self._lock:
            sess = self._sessions.pop(browser_name, None)
        if sess:
            getattr(sess, "close_hard", sess.close)()
            if self._active_browser == browser_name:
                self._active_browser = ""
            return f"{browser_name} closed."
        return f"No active session for: {browser_name}"

    def close_all(self) -> str:
        with self._lock:
            names    = list(self._sessions.keys())
            sessions = list(self._sessions.values())
            self._sessions.clear()
            self._active_browser = ""
        for s in sessions:
            try:
                getattr(s, "close_hard", s.close)()
            except Exception:
                pass
        return "All browsers closed: " + (", ".join(names) if names else "none")

    def list_sessions(self) -> str:
        with self._lock:
            if not self._sessions:
                return "No active browser sessions."
            lines = []
            for name in self._sessions:
                marker = " ◀ active" if name == self._active_browser else ""
                lines.append(f"  • {name}{marker}")
            return "Open browsers:\n" + "\n".join(lines)


_registry = _SessionRegistry()

# Every action this tool answers to. One list, used by the failure message and
# by nothing else — it exists so that being told "that is not an action" also
# tells you what the actions ARE.
_ACTIONS = (
    "go_to", "search", "new_tab", "close_tab", "list_tabs", "switch_tab", "zoom_tab", "play_music", "skip_ad", "reopen_tab", "history", "open_history",
    "click", "smart_click", "type", "smart_type", "fill_form", "press",
    "scroll", "get_text", "get_url", "screenshot",
    "back", "forward", "reload",
    "switch", "list_browsers", "close", "close_all",
)


# True: go_to / search / new_tab open in Jarvis's own Chrome (controllable tabs).
# False: they open in the user's normal browser, as before.
_USE_JARVIS_CHROME = True


def _unknown_action(action: str) -> str:
    """Refuse an action this tool does not have, and say what it does have.

    THE OLD ANSWER WAS A SENTENCE, AND A SENTENCE IS NOT A FAILURE
        `f"Unknown browser action: '{action}'"` is a plain string. Nothing above
        this file could tell it apart from a success: it does not start with a
        status, so `outcome.is_problem` reads it as fine, the screen agent's
        loop counted the step as performed, and the assistant said the browser
        control function "couldn't understand the action" only because the model
        happened to read the English.

        Worse, it taught nothing. A caller told "unknown action 'open'" and
        nothing else has exactly one move available, which is to guess again.
        Observed doing precisely that: open, then "", then open.

    So this is a real failure with the valid list attached. A planner that
    reads it can correct itself on the next attempt instead of re-rolling.
    """
    return outcome.failed(
        "browser_control",
        f"there is no browser action called {action or '(empty)'!r}",
        valid_actions=", ".join(_ACTIONS))


def browser_control(
    parameters:    dict = None,
    response=None,
    player=None,
    session_memory=None,
) -> str:
    params  = parameters or {}
    action  = params.get("action", "").lower().strip()
    browser = params.get("browser", "").lower().strip() or None
    result  = _unknown_action(action)

    if action == "switch":
        target = browser or params.get("target", "").lower().strip()
        result = _registry.switch(target) if target else "Please specify a browser."
        _log(player, result)
        return result

    if action == "list_browsers":
        result = _registry.list_sessions()
        _log(player, result)
        return result

    if action == "close_all":
        result = _registry.close_all()
        _log(player, result)
        return result

    if action == "close":
        target = browser or _registry._active_browser
        result = _registry.close_one(target) if target else "No browser specified."
        _log(player, result)
        return result

    # ── Navigation is ALWAYS native ──────────────────────────────────────────
    # go_to / search / new_tab open the site in the user's own browser —
    # their own profile, logged-in accounts and start page; exactly as if the
    # user had opened it themselves. A controlled window with about:blank never
    # opens here. The only exception: if an automation flow is already running,
    # navigation continues in that window (so multi-step tasks aren't split).
    if action in ("go_to", "search", "new_tab"):
        if _USE_JARVIS_CHROME or _registry.has(browser):
            sess = _registry.get(browser)
            try:
                # dead context: the window was closed, so relaunch it
                try:
                    if sess._context is not None and not sess._context.pages:
                        sess._context = None
                        sess._page = None
                except Exception:
                    sess._context = None
                    sess._page = None
                sess.run(sess._launch())
                if action == "search":
                    result = sess.run(sess.search(params.get("query", ""),
                                                  params.get("engine", "google")))
                elif action == "new_tab":
                    result = sess.run(sess.new_tab(params.get("url", "")))
                else:
                    result = sess.run(sess.go_to(params.get("url", "")))
            except concurrent.futures.TimeoutError:
                result = f"Browser action '{action}' timed out (60s)."
            except Exception as e:
                result = f"Browser error ({action}): {e}"
            _log(player, result)
            return result

        if action == "search":
            base    = _SEARCH_ENGINES.get(params.get("engine", "google").lower(),
                                          _SEARCH_ENGINES["google"])
            nav_url = base + params.get("query", "").replace(" ", "+")
        else:
            nav_url = params.get("url", "").strip()

        result = _open_native(nav_url, browser)
        # Remembered unless it outright FAILED. `unverified` is now the normal
        # answer for a native open - the browser does not report back - and
        # treating that as a problem would stop the automation session ever
        # resuming the page the user is actually looking at.
        if nav_url and not result.startswith(f"status={outcome.FAILED} "):
            _registry.note_native_url(_normalize_url(nav_url))
        _log(player, result)
        return result

    # ── Interactive actions (click/type/read…) ───────────────────────────────
    # These require a physically controllable browser; the automation window
    # only opens here, and as soon as it opens it goes to the user's last
    # navigated page — it doesn't sit on a blank page.
    try:
        sess = _registry.get(browser)
    except Exception as e:
        result = f"Could not start browser session: {e}"
        _log(player, result)
        return result

    try:
        last = _registry.pop_native_url()
        if last:
            try:
                sess.run(sess.go_to(last))
            except Exception as e:
                print(f"[Browser] Could not resume last page ({last}): {e}")

        if action == "click":
            result = sess.run(sess.click(params.get("selector"), params.get("text")))
        elif action == "type":
            result = sess.run(sess.type_text(
                params.get("selector"), params.get("text", ""), params.get("clear_first", True)))
        elif action == "scroll":
            result = sess.run(sess.scroll(params.get("direction", "down"), int(params.get("amount", 500))))
        elif action == "fill_form":
            result = sess.run(sess.fill_form(params.get("fields", {})))
        elif action == "smart_click":
            result = sess.run(sess.smart_click(params.get("description", "")))
        elif action == "smart_type":
            result = sess.run(sess.smart_type(params.get("description", ""), params.get("text", "")))
        elif action == "get_text":
            result = sess.run(sess.get_text())
        elif action == "get_url":
            result = sess.run(sess.get_url())
        elif action == "press":
            result = sess.run(sess.press(params.get("key", "Enter")))
        elif action == "skip_ad":  # ADSKIP13
            result = sess.run(sess.skip_ad(), timeout=30)
        elif action == "play_music":  # PLAYMUSIC12
            from actions.youtube_video import _handle_play
            result = _handle_play({"query": str(params.get("description") or params.get("text") or params.get("query") or "").strip()}, None)
            try:
                sess.run(sess.install_ad_skipper(), timeout=30)
            except Exception as _e:
                print(f"[Browser] ad skipper not installed: {_e}")
        elif action == "reopen_tab":  # TABS16
            result = sess.run(sess.reopen_tab(), timeout=40)
        elif action == "history":
            result = sess.run(sess.history(str(params.get("description") or params.get("text") or params.get("query") or "")), timeout=30)
        elif action == "open_history":  # HIST17
            result = sess.run(sess.open_history(), timeout=30)
        elif action == "zoom_tab":
            result = sess.run(sess.zoom_tab(params.get("description") or params.get("text") or "in"))
        elif action == "list_tabs":
            result = sess.run(sess.list_tabs())
        elif action == "switch_tab":
            result = sess.run(sess.switch_tab(params.get("description") or params.get("text") or ""))
        elif action == "close_tab":
            result = sess.run(sess.close_tab())
        elif action == "screenshot":
            result = sess.run(sess.screenshot(params.get("path")))
        elif action == "back":
            result = sess.run(sess.back())
        elif action == "forward":
            result = sess.run(sess.forward())
        elif action == "reload":
            result = sess.run(sess.reload())
        else:
            result = _unknown_action(action)

    except concurrent.futures.TimeoutError:
        result = f"Browser action '{action}' timed out (60s)."
    except Exception as e:
        result = f"Browser error ({action}): {e}"

    _log(player, result)
    return result


def _log(player, text: str):
    # ONE line, once. This printed the same string twice whenever a player was
    # attached - which is always, in the real app - and the second copy read in
    # the terminal like a second navigation. "Opened in operagx: <url>" twice in
    # a row looks exactly like the browser being opened twice, and time was
    # spent looking for a double-open that had never happened.
    print(f"[Browser] {str(text)[:80]}")


# ── Tool declaration (auto-discovered by core/action_loader.py) ──────────────
TOOL = {
    "name": "browser_control",
    "description": (
        "Controls the web browser and everything INSIDE a web page: open an "
        "address, search, click, type, scroll, read the page, manage tabs, go "
        "back and forward. Anything happening on a website is this tool - it "
        "reads the page itself, which nothing else in the assistant can do. "
        "THIS TOOL OPENS THE BROWSER ITSELF. Never call open_app for the "
        "browser first - doing both launches it twice, the second copy on a "
        "different profile with none of the user's sign-ins. 'Open Chrome and "
        "go to YouTube' is ONE call to this tool. "
        "NEVER INVENT AN ADDRESS. Only pass a url you actually know. Anything "
        "belonging to the user personally - their own channel, profile, "
        "account page, inbox or playlist - has an address you do NOT know, and "
        "guessing a path produces an error page that looks like a working one. "
        "When the exact address is not known: open the site's own address "
        "(youtube.com, instagram.com) and get to the rest with smart_click on "
        "what the page shows, or use action='search', or ask the user. A "
        "guessed path is never acceptable. "
        "TO SKIP A YOUTUBE AD use action='skip_ad' (never smart_click on a skip button); ads are also skipped automatically while music plays. TO CLOSE ONE TAB use action='close_tab'. Use 'close' or 'close_all' ONLY when the user explicitly says to close the whole browser or all browsers. TO OPEN THE HISTORY PAGE ON SCREEN (the user says 'open the history') use action='open_history'; use action='history' only to read or search the list aloud. TO REOPEN A TAB THE USER CLOSED use action='reopen_tab'. TO LOOK THROUGH THE BROWSING HISTORY use action='history' with 'description' = words to look for (empty = the most recent pages); never say you cannot reopen tabs or read the history. FOR ANY REQUEST TO PLAY MUSIC, A SONG, AN ARTIST, AN ALBUM OR A VIDEO, use action='play_music' with 'description' = what to play (for example 'Querida Juan Gabriel'): it finds the first real video on YouTube and plays it in the assistant's own browser, signed in. NEVER search Google for it and never use go_to or search for music. Only use another app (open_app) when the user names a different music app such as Spotify. TO CLICK OR TYPE ON A PAGE, PREFER action='zoom_tab' zooms the active tab of the assistant's own browser, with 'description' = 'in' to zoom in / increase / enlarge, 'out' to zoom out / decrease, 'reset' to go back to normal; ONLY use a percentage when the user says an exact one (never send 100% to mean 'zoom in') (use it instead of computer_settings zoom for pages it opened); action='list_tabs' lists the open tabs; action='switch_tab' goes to one, with 'description' holding its number (1 = leftmost) or a word from its title or address. action='smart_click' or "
        "action='smart_type' with a 'description' of what the thing SAYS on "
        "screen - the visible label, in the page's own language. They search "
        "the page by role, label, placeholder and text and find it. Plain "
        "'click' with a 'selector' needs a CSS selector that is exactly right "
        "for that site's markup, which is not something to guess at; use it "
        "only when the selector is known. "
        "For a job on a page that takes several steps - open a site, then find "
        "and click something on it - call 'screen_agent' instead: it plans the "
        "steps, calls this tool for each of them, and checks after every one "
        "that it actually worked. "
        "Read the status it returns. 'done' means it was confirmed - for an "
        "open, the url reported back is the page's OWN address, so if it "
        "differs from what was asked for the site redirected and the user "
        "should be told. 'unverified' means the address was handed to a browser "
        "that does not report back: whether the page loaded, redirected or does "
        "not exist is unknown, so say it was opened but NOT confirmed and never "
        "that the page is up. 'failed' means nothing happened."
    ),
    "brief": (
        "Controls the web browser: open a URL, navigate, click, read the page."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "go_to | search | click | type | scroll | fill_form | smart_click | smart_type | get_text | get_url | press | new_tab | close_tab | list_tabs | switch_tab | zoom_tab | play_music | skip_ad | reopen_tab | history | open_history | screenshot | back | forward | reload | switch | list_browsers | close | close_all"
            },
            "browser": {
                "type": "STRING",
                "description": "Target browser: chrome | edge | firefox | opera | operagx | brave | vivaldi | safari. Omit to use the currently active browser."
            },
            "url": {
                "type": "STRING",
                "description": "URL for go_to / new_tab action"
            },
            "query": {
                "type": "STRING",
                "description": "Search query for search action"
            },
            "engine": {
                "type": "STRING",
                "description": "Search engine: google | bing | duckduckgo | yandex (default: google)"
            },
            "selector": {
                "type": "STRING",
                "description": "CSS selector for click/type"
            },
            "text": {
                "type": "STRING",
                "description": "Text to click or type"
            },
            "description": {
                "type": "STRING",
                "description": "Element description for smart_click/smart_type"
            },
            "direction": {
                "type": "STRING",
                "description": "up | down for scroll"
            },
            "amount": {
                "type": "INTEGER",
                "description": "Scroll amount in pixels (default: 500)"
            },
            "key": {
                "type": "STRING",
                "description": "Key name for press action (e.g. Enter, Escape, F5)"
            },
            "path": {
                "type": "STRING",
                "description": "Save path for screenshot"
            },
            "incognito": {
                "type": "BOOLEAN",
                "description": "Open in private/incognito mode"
            },
            "clear_first": {
                "type": "BOOLEAN",
                "description": "Clear field before typing (default: true)"
            }
        },
        "required": [
            "action"
        ]
    },
    "handler": browser_control,
}
