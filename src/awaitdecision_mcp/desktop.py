"""The desktop app for Windows (``AwaitDecision MCP.exe``): the server and an icon in the notification area.

    AwaitDecision MCP.exe [--port 8077] [--background]

It runs the server in this process, opens the UI in an app window (Edge, Chrome or Brave) or in the default browser,
and shows a tray icon whose menu opens the UI or quits; quitting stops the server. ``--background`` (used at login)
starts without opening the UI. If something already answers on the port, it opens the UI there and exits, so a second
start of the app does not run a second server.

On Linux the installed app is a systemd user service and the top-bar script in ``desktop/linux/`` instead; this module
runs on Linux too, for trying it out, when pystray and Pillow are installed (``uv sync --group desktop``).
"""

import argparse
import contextlib
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

import uvicorn

from awaitdecision_mcp.config import PROJECT_DIR, STOP_TIMEOUT_SECONDS, user_data_dir

APP_NAME = "AwaitDecision MCP"
START_TIMEOUT = 30
CHROMIUM_BROWSERS = ("msedge", "chrome", "google-chrome", "chromium", "chromium-browser", "microsoft-edge", "brave")
log = logging.getLogger("awaitdecision_mcp.desktop")


def resource_dir() -> Path:
    """The icons: bundled next to the code in a frozen build, in ``desktop/icons`` of the project otherwise."""
    bundle = getattr(sys, "_MEIPASS", None)
    return Path(bundle) / "icons" if bundle else PROJECT_DIR / "desktop" / "icons"


def is_up(url: str) -> bool:
    try:
        with urllib.request.urlopen(f"{url}/api/projects", timeout=1) as response:
            return response.status == 200
    except OSError:
        return False


def wait_until_up(url: str, timeout: float = START_TIMEOUT, alive=lambda: True) -> bool:
    """True once the server answers; False after ``timeout``, or as soon as ``alive()`` says it has given up."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and alive():
        if is_up(url):
            return True
        time.sleep(0.2)
    return False


def find_app_browser(platform: str = sys.platform, environ: dict[str, str] | None = None) -> str | None:
    """A Chromium-based browser that can open the UI in a window of its own (``--app``), if one is installed."""
    environ = os.environ if environ is None else environ
    if platform == "win32":
        roots = [environ.get(k) for k in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
        candidates = [
            Path(root) / sub
            for root in roots
            if root
            for sub in (
                "Microsoft/Edge/Application/msedge.exe",
                "Google/Chrome/Application/chrome.exe",
                "BraveSoftware/Brave-Browser/Application/brave.exe",
            )
        ]
        return next((str(c) for c in candidates if c.is_file()), None)
    return next((path for name in CHROMIUM_BROWSERS if (path := shutil.which(name))), None)


def open_ui(url: str) -> None:
    browser = find_app_browser()
    if browser:
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        subprocess.Popen(
            [browser, f"--app={url}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=flags,
            start_new_session=sys.platform != "win32",
        )
    else:
        webbrowser.open(url)


def show_error(message: str) -> None:
    log.error(message)
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, APP_NAME, 0x10)  # MB_ICONERROR
    else:
        print(message, file=sys.stderr)


def send_output_to_log(folder: Path) -> Path:
    """A windowed build has no console (``sys.stdout`` is None), so the server's output goes to a file."""
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / "awaitdecision-mcp.log"
    with contextlib.suppress(OSError):
        if path.stat().st_size > 5 * 1024 * 1024:
            path.replace(path.with_suffix(".log.1"))
    stream = open(path, "a", encoding="utf-8", buffering=1)  # stays open for the life of the process
    sys.stdout = sys.stderr = stream
    return path


class ServerThread(threading.Thread):
    def __init__(self, port: int) -> None:
        super().__init__(name="server", daemon=True)
        config = uvicorn.Config(
            "awaitdecision_mcp.main:create_app",
            factory=True,
            host="127.0.0.1",
            port=port,
            log_level="info",
            timeout_graceful_shutdown=STOP_TIMEOUT_SECONDS,
        )
        self.server = uvicorn.Server(config)

    def run(self) -> None:
        self.server.run()  # off the main thread uvicorn installs no signal handlers

    def stop(self) -> None:
        self.server.should_exit = True
        self.join(timeout=10)


def run_tray(url: str, server: ServerThread) -> None:
    import pystray
    from PIL import Image

    def quit_app(icon, _item) -> None:
        icon.visible = False
        server.stop()
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem(f"Open {APP_NAME}", lambda: open_ui(url), default=True),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(f"Server: running on {url}", None, enabled=False),
        pystray.MenuItem("Quit (stops the server)", quit_app),
    )
    image = Image.open(resource_dir() / "awaitdecision-mcp.ico")
    pystray.Icon("awaitdecision-mcp", image, APP_NAME, menu).run()


def main() -> None:
    parser = argparse.ArgumentParser(prog="awaitdecision-mcp-desktop", description=f"Start the {APP_NAME} desktop app.")
    parser.add_argument("--port", type=int, default=8077)
    parser.add_argument("--background", action="store_true", help="start without opening the UI (at login)")
    args = parser.parse_args()
    url = f"http://localhost:{args.port}"

    if sys.stdout is None or getattr(sys, "frozen", False):
        log_file = send_output_to_log(user_data_dir())
    else:
        log_file = None
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if is_up(url):  # already running: this app from an earlier start, or a server started by hand
        if not args.background:
            open_ui(url)
        return

    server = ServerThread(args.port)
    server.start()
    if not wait_until_up(url, alive=server.is_alive) and not is_up(url):
        where = f" See {log_file}." if log_file else ""
        show_error(f"The server did not start on port {args.port}; another program may be using it.{where}")
        server.stop()
        sys.exit(1)
    if not args.background:
        open_ui(url)
    run_tray(url, server)


if __name__ == "__main__":
    main()
