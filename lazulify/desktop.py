"""The desktop window: a native shell around the local interface, plus Spotify's own player.

Two windows share one browser profile kept in Lazulify's data folder:

* the interface, loaded from the loopback server. It can ask this module for the two things a
  page cannot do alone: go full screen, and open the system's folder dialog;
* Spotify's web player. The person signs in there, on Spotify's own page, and when the
  built-in audio engine is on that same page is what decodes the sound. It gets no Python
  bridge. Out of sight it is parked, not hidden: a hidden WebView2 page stops its media, so
  the window stays open off screen, out of the taskbar and Alt+Tab, and the music plays.

The one value read out of the second window is the ``sp_dc`` session cookie. It goes straight
to SpotAPI in memory: never to disk, a log, the interface, or anywhere that is not Spotify.

Start-up is ordered for the window to appear as soon as possible. The loopback port is taken
at once, the server (aiohttp, SpotAPI, the Core) is imported and built on its own thread, and
meanwhile the main thread loads .NET and WebView2 and shows the window. A page that asks
before the server is up simply waits in the port's queue.
"""

from __future__ import annotations

import asyncio
import ctypes
import hashlib
import logging
import os
import socket
import sys
import threading
from collections.abc import Callable, Coroutine
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

import webview  # type: ignore[import-untyped]

from .config import APP_NAME, WEB_DIR, Settings, data_dir

if TYPE_CHECKING:
    from spotapi.types import LoginExpired

    from .service import Core
else:
    # The server side is imported by Backend's thread while the window opens (see _work),
    # which also puts SpotAPI's LoginExpired here before anything can sign in.
    class LoginExpired(Exception):
        """Stands in until SpotAPI is imported; never raised."""

log = logging.getLogger("lazulify.desktop")

PLAYER_HOST = "open.spotify.com"
PLAYER_URL = f"https://{PLAYER_HOST}/"
# A page on the player's origin that is not the player: enough to read the saved session
# without announcing a playback device when the audio engine is off.
SESSION_URL = f"https://{PLAYER_HOST}/robots.txt"
LOGIN_URL = "https://accounts.spotify.com/login?continue=https%3A%2F%2Fopen.spotify.com%2F"
BLANK = "about:blank"
LOGIN_TIMEOUT = 45.0
DEFAULT_SIZE = (1440, 900)
MIN_SIZE = (900, 600)

Json = dict[str, Any]


class Backend:
    """The local server on its own event loop and thread, beside the native one."""

    def __init__(
        self, *, port: int, demo: bool, dev: bool, on_core: Callable[[Core], None] | None = None
    ) -> None:
        self.loop = asyncio.new_event_loop()
        self.core: Core | None = None
        self.on_core = on_core
        self._runner: Any = None
        self._ready = threading.Event()
        self._error: BaseException | None = None
        # Listening from the first moment: the window can ask for its page while the server
        # is still being imported, and the request waits here instead of being refused.
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self._socket.bind(("127.0.0.1", port))
            self._socket.listen(128)
        except OSError:
            self._socket.close()
            raise
        self._thread = threading.Thread(
            target=self._work, args=(port, demo, dev), name="lazulify-server", daemon=True
        )

    def begin(self) -> None:
        """Start importing and building the server, without waiting for it."""
        self._thread.start()

    def wait(self, timeout: float = 60) -> Core:
        """The Core, once the server answers. Raises what stopped it from starting."""
        if not self._ready.wait(timeout):
            raise RuntimeError("O servidor local não iniciou a tempo.")
        if self._error is not None:
            raise self._error
        assert self.core is not None
        return self.core

    def start(self) -> Core:
        self.begin()
        return self.wait()

    def _work(self, port: int, demo: bool, dev: bool) -> None:
        asyncio.set_event_loop(self.loop)

        async def boot() -> None:
            global LoginExpired
            from aiohttp import web
            from spotapi.types import LoginExpired

            from . import __version__
            from .server import create_app
            from .service import Core

            self.core = Core(demo=demo)
            if self.on_core is not None:
                self.on_core(self.core)
            # The same as server.serve(), on the socket that is already listening.
            runner = web.AppRunner(create_app(self.core, port=port, dev=dev), access_log=None)
            await runner.setup()
            self._runner = runner
            await web.SockSite(runner, self._socket).start()
            logging.getLogger("lazulify.server").info(
                "Lazulify %s em http://127.0.0.1:%s", __version__, port
            )

        try:
            self.loop.run_until_complete(boot())
        except BaseException as error:
            self._error = error
            self._ready.set()
            self._socket.close()
            self.loop.close()
            return
        self._ready.set()
        try:
            self.loop.run_forever()
        finally:
            self.loop.close()

    def call(self, coroutine: Coroutine[Any, Any, Any], timeout: float) -> Any:
        """Run a coroutine on the server loop from a native thread, and wait for it."""
        future = asyncio.run_coroutine_threadsafe(coroutine, self.loop)
        try:
            return future.result(timeout)
        except BaseException:
            future.cancel()
            raise

    def post(self, function: Any, *args: Any) -> None:
        if not self.loop.is_closed():
            self.loop.call_soon_threadsafe(function, *args)

    def stop(self) -> None:
        async def shut() -> None:
            if self._runner is not None:
                await self._runner.cleanup()

        if not self._thread.is_alive():
            self._socket.close()
            return
        # Closed while still starting: let the start finish, then shut down in order.
        self._ready.wait(60)
        if self._error is not None:
            return
        try:
            self.call(shut(), 15)
        except Exception as error:
            log.warning("shutdown was not clean (%s)", type(error).__name__)
        self.post(self.loop.stop)
        self._thread.join(5)


class Shell:
    """Own the two windows and answer the few things only a native window can do."""

    def __init__(self, backend: Backend, *, demo: bool) -> None:
        self.backend = backend
        self.demo = demo
        self.main: Any = None
        self.spotify: Any = None
        self._lock = threading.Lock()
        self._picking = threading.Lock()
        self._quitting = False
        self._fullscreen = False
        self._maximized = False
        self._parked = False
        self._login_open = False
        self._importing = False
        self._imported: bytes | None = None

    @property
    def core(self) -> Core:
        """The Core; anything that needs it before the server is up waits for it here."""
        return self.backend.wait()

    def attach(self, core: Core) -> None:
        """Called by the backend as soon as the Core exists, before the first request."""
        core.desktop = {"available": True, "command": self.command, "on_logout": self.forget}

    def watch(self) -> None:
        """Beside the open window: if the server cannot start, close instead of staying blank."""
        try:
            self.backend.wait()
        except BaseException as error:
            log.error("the local server did not start (%s)", type(error).__name__)
            self._quitting = True
            for window in (self.spotify, self.main):
                try:
                    if window is not None:
                        window.destroy()
                except Exception:
                    pass

    # ------------------------------------------------------------- windows
    def open_windows(self, url: str) -> None:
        # Read straight from the settings file: the Core that owns it is still being built.
        settings = Settings()
        saved = settings.get("window")
        size = DEFAULT_SIZE
        maximized = False
        if isinstance(saved, dict):
            width, height = saved.get("width"), saved.get("height")
            if isinstance(width, int) and isinstance(height, int):
                size = (max(MIN_SIZE[0], min(width, 7680)), max(MIN_SIZE[1], min(height, 4320)))
            maximized = saved.get("maximized") is True
        self._maximized = maximized
        self.main = webview.create_window(
            APP_NAME,
            url,
            width=size[0],
            height=size[1],
            min_size=MIN_SIZE,
            maximized=maximized,
            background_color="#0A0F2C",
            text_select=True,
        )
        self.main.events.maximized += self._on_maximized
        self.main.events.restored += self._on_restored
        self.main.events.closing += self._main_closing
        self.main.events.closed += self._main_closed
        if self.demo:
            return
        self.spotify = webview.create_window(
            f"Spotify · motor de áudio do {APP_NAME}",
            PLAYER_URL if settings.get("audio_engine") else SESSION_URL,
            width=1100,
            height=780,
            min_size=(480, 600),
            hidden=True,
            background_color="#121212",
            text_select=True,
        )
        self.spotify.events.loaded += self._spotify_loaded
        self.spotify.events.closing += self._spotify_closing

    def _engine_on(self) -> bool:
        return bool(self.core.settings.get("audio_engine"))

    def _on_maximized(self) -> None:
        self._maximized = True

    def _on_restored(self) -> None:
        self._maximized = False

    def _main_closing(self) -> None:
        """Remember the window size for next time. Runs on the native thread."""
        try:
            state: Json = {"maximized": self._maximized and not self._fullscreen}
            previous = self.core.settings.get("window")
            if self._maximized or self._fullscreen:
                if isinstance(previous, dict):
                    state["width"], state["height"] = previous.get("width"), previous.get("height")
            else:
                state["width"], state["height"] = int(self.main.width), int(self.main.height)
            self.core.settings.set("window", state)
        except Exception as error:
            log.debug("window size not saved (%s)", type(error).__name__)

    def _main_closed(self) -> None:
        """The interface is the application: when it goes, the audio engine goes too."""
        self._quitting = True
        window = self.spotify
        if window is not None:
            try:
                window.destroy()
            except Exception as error:
                log.debug("audio engine window already gone (%s)", type(error).__name__)

    def _spotify_closing(self) -> bool:
        """Closing the Spotify window only hides it, so the music does not stop."""
        if self._quitting:
            return True
        threading.Thread(target=self._dismiss_spotify, name="lazulify-engine-hide", daemon=True).start()
        return False

    def _dismiss_spotify(self) -> None:
        was_login, self._login_open = self._login_open, False
        self._hide_spotify()
        if was_login and self.core.client is None:
            self._navigate(PLAYER_URL if self._engine_on() else BLANK)

    def _hide_spotify(self) -> None:
        """Take the Spotify window out of sight while its page keeps playing."""
        if self._park(True):
            return
        try:
            self.spotify.hide()
        except Exception as error:
            log.debug("could not hide the Spotify window (%s)", type(error).__name__)

    def _show_spotify(self) -> None:
        self._park(False)
        self.spotify.show()

    def _park(self, away: bool) -> bool:
        """
        Move the Spotify window off screen and out of the taskbar (away) or back. WebView2
        suspends the media of a hidden window, which left the engine silent at 0:00, so the
        window is kept shown where nobody sees it instead. False where this is not Windows.
        """
        if sys.platform != "win32" or self.spotify is None:
            return False
        try:
            hwnd = _handle(self.spotify)
            if not hwnd:
                return False
            user32 = ctypes.windll.user32
            user32.GetWindowLongW.restype = ctypes.c_long
            style = user32.GetWindowLongW(hwnd, _GWL_EXSTYLE)
            if away:
                user32.SetWindowLongW(hwnd, _GWL_EXSTYLE, (style | _WS_EX_TOOLWINDOW) & ~_WS_EX_APPWINDOW)
                user32.SetWindowPos(hwnd, None, _PARKED, _PARKED, 0, 0, _SWP_QUIET)
                user32.ShowWindow(hwnd, _SW_SHOWNOACTIVATE)
            else:
                user32.ShowWindow(hwnd, _SW_HIDE)
                user32.SetWindowLongW(hwnd, _GWL_EXSTYLE, (style & ~_WS_EX_TOOLWINDOW) | _WS_EX_APPWINDOW)
                left = max(0, (user32.GetSystemMetrics(0) - 1100) // 2)
                top = max(0, (user32.GetSystemMetrics(1) - 780) // 2)
                user32.SetWindowPos(hwnd, None, left, top, 0, 0, _SWP_QUIET)
            log.info("audio engine window %s", "parked off screen" if away else "brought back")
            return True
        except Exception as error:
            log.warning("could not park the Spotify window (%s)", type(error).__name__)
            return False

    def _navigate(self, url: str) -> None:
        try:
            self.spotify.load_url(url)
        except Exception as error:
            log.warning("could not open %s (%s)", urlsplit(url).hostname or url, type(error).__name__)

    def _on_player(self) -> bool:
        try:
            parts = urlsplit(self.spotify.get_current_url() or "")
        except Exception:
            return False
        return parts.hostname == PLAYER_HOST and parts.path != urlsplit(SESSION_URL).path

    # ------------------------------------------------------------- session
    def _spotify_loaded(self) -> None:
        """Pick up the session once Spotify's own pages say the person is signed in."""
        window = self.spotify
        if window is None or self._quitting:
            return
        if not self._parked and not self._login_open:
            # The window starts hidden; parked instead, its page can play from the first track.
            self._parked = self._park(True)
        try:
            host = urlsplit(window.get_current_url() or "").hostname
        except Exception:
            return
        if host != PLAYER_HOST:
            return
        with self._lock:
            if self._importing:
                return
            self._importing = True
        try:
            self._import_session(window)
        finally:
            self._importing = False

    def _import_session(self, window: Any) -> None:
        value = None
        try:
            for jar in window.get_cookies() or []:
                morsel = jar.get("sp_dc")
                if morsel is not None and morsel.value:
                    value = morsel.value
                    break
        except Exception as error:
            log.warning("could not read the Spotify session (%s)", type(error).__name__)
            return
        if not value:
            return
        digest = hashlib.sha256(value.encode()).digest()
        if digest != self._imported or self.core.client is None:
            try:
                self.backend.call(self.core.authenticate("sp_dc=" + value), LOGIN_TIMEOUT)
            except LoginExpired:
                log.info("the saved Spotify session is no longer valid")
                self._say("Sua sessão do Spotify expirou. Entre de novo nas Configurações.")
                return
            except Exception as error:
                log.warning("sign-in did not complete (%s)", type(error).__name__)
                self._say("Não deu para falar com o Spotify agora. Tente entrar de novo em instantes.")
                return
            self._imported = digest
        if self._login_open:
            self._login_open = False
            self._hide_spotify()
        if not self._engine_on():
            self._navigate(BLANK)

    def _say(self, text: str) -> None:
        self.backend.post(self.core.announce, text, "error")

    def forget(self) -> None:
        """Signing out of Lazulify also signs its private Spotify window out."""
        if self.spotify is None:
            return
        threading.Thread(target=self._forget, name="lazulify-signout", daemon=True).start()

    def _forget(self) -> None:
        self._imported = None
        self._login_open = False
        self._hide_spotify()
        self._navigate(BLANK)
        try:
            self.spotify.clear_cookies()
        except Exception as error:
            log.warning("could not clear the Spotify session (%s)", type(error).__name__)

    # ------------------------------------------------------------ commands
    def command(self, action: str, body: Json) -> Json:
        """Called from the local API, on a worker thread."""
        if action == "fullscreen":
            return self._set_fullscreen(body.get("on"))
        if action == "pick_folder":
            return self._pick_folder(body.get("start"))
        if self.demo or self.spotify is None:
            raise ValueError("O modo demonstração não usa conta nem motor de áudio.")
        if action == "login":
            self._login_open = True
            self._navigate(LOGIN_URL)
            self._show_spotify()
        elif action == "engine_show":
            self._set_engine(True)
            self._show_spotify()
        elif action == "engine_on":
            self._set_engine(True)
        elif action == "engine_off":
            self._set_engine(False)
        else:
            raise ValueError("Comando desconhecido.")
        return {"ok": True}

    def _set_fullscreen(self, wanted: object) -> Json:
        with self._lock:
            target = (not self._fullscreen) if not isinstance(wanted, bool) else wanted
            if target != self._fullscreen:
                self.main.toggle_fullscreen()
                self._fullscreen = target
            return {"fullscreen": self._fullscreen}

    def _pick_folder(self, start: object) -> Json:
        """Ask for a folder in the system's own dialog. Only the chosen path comes back."""
        if not self._picking.acquire(blocking=False):
            raise ValueError("O seletor de pasta já está aberto.")
        try:
            where = start if isinstance(start, str) and start else os.path.expanduser("~")
            while not os.path.isdir(where) and os.path.dirname(where) != where:
                where = os.path.dirname(where)
            chosen = self.main.create_file_dialog(webview.FileDialog.FOLDER, directory=where)
        finally:
            self._picking.release()
        return {"path": str(chosen[0]) if chosen else None}

    def _set_engine(self, enabled: bool) -> None:
        self.core.settings.set("audio_engine", enabled)
        if not enabled:
            self._hide_spotify()
            self._navigate(BLANK)
        elif not self._on_player():
            self._navigate(PLAYER_URL)
        self.backend.post(self.core.session_changed)


_GWL_EXSTYLE = -20
_WS_EX_TOOLWINDOW = 0x00000080
_WS_EX_APPWINDOW = 0x00040000
_SW_HIDE = 0
_SW_SHOWNOACTIVATE = 4
_SWP_QUIET = 0x0001 | 0x0004 | 0x0010  # keep size and z-order, do not activate
_PARKED = -32000


def _handle(window: Any) -> int:
    """The native window handle of a pywebview window on Windows, or 0."""
    form = getattr(window, "native", None)
    if form is None:
        return 0
    return int(form.Handle.ToInt64())


def _taskbar_identity() -> None:
    """Show Lazulify's own icon in the Windows taskbar instead of Python's."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"{APP_NAME}.Player")
    except Exception:
        pass


def run(*, port: int, demo: bool = False, dev: bool = False) -> None:
    """Open the application window and block until it is closed."""
    # The web player is told to start playing by Lazulify, not by a click inside its page.
    os.environ.setdefault(
        "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "--autoplay-policy=no-user-gesture-required"
    )
    _taskbar_identity()
    backend = Backend(port=port, demo=demo, dev=dev)
    shell = Shell(backend, demo=demo)
    backend.on_core = shell.attach
    backend.begin()
    try:
        shell.open_windows("http://localhost:5173/" if dev else f"http://127.0.0.1:{port}/")
        icon = WEB_DIR / "icon.ico"
        webview.start(
            shell.watch,
            private_mode=False,
            storage_path=str(data_dir() / "webview"),
            debug=dev,
            icon=str(icon) if icon.is_file() else None,
        )
        backend.wait()  # the window is closed: if the server never started, say why
    finally:
        backend.stop()
