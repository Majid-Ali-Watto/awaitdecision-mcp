"""Settings read from the environment, and the fixed limits the app is built around.

Environment variables:

- ``AWAITDECISION_DB_PATH``: the SQLite database file. Default: ``data/questions.db`` in the project folder; in the
  installed desktop app (a frozen build, which has no project folder) ``questions.db`` in the user's data folder:
  ``~/.local/share/awaitdecision-mcp`` (or ``$XDG_DATA_HOME``) on Linux, ``%LOCALAPPDATA%\\AwaitDecision MCP`` on
  Windows.
- ``AWAITDECISION_ALLOWED_HOSTS``: comma-separated host names the app answers to.
  Default: ``localhost,127.0.0.1,[::1]``. Requests with another ``Host`` header are refused, which blocks
  DNS-rebinding attacks from web pages.
- ``AWAITDECISION_MCP_WRITE``: ``1`` keeps the MCP tool that saves questions, ``create_question``; ``0`` (or
  ``false``, ``no``, ``off``) removes it, leaving MCP read-only. Default: ``1``.

The MCP endpoint needs the bearer token in ``mcp-token``, next to the database (see ``auth.py``).
"""

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from awaitdecision_mcp.auth import TOKEN_FILE_NAME

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PACKAGE_DIR.parent.parent
STATIC_DIR = PACKAGE_DIR / "static"

# A question that is not done and has not changed for this many days is stale.
STALE_DAYS = 14
# Questions stay in the trash this long; older ones are purged when the app starts.
TRASH_DAYS = 30
ATTACHMENT_MAX_BYTES = 5 * 1024 * 1024
# Any other request body (JSON) larger than this is refused before it is read.
JSON_MAX_BYTES = 1024 * 1024
SEARCH_MAX_TERMS = 10
# Automatic database copies: how many are kept, and at most one per this many hours.
BACKUP_KEEP = 10
BACKUP_MIN_HOURS = 1
# When the server stops, unfinished requests get this long; without a limit one stuck request blocks the stop.
STOP_TIMEOUT_SECONDS = 5

DEFAULT_ALLOWED_HOSTS = ("localhost", "127.0.0.1", "[::1]")
# The MCP tool that saves questions takes at most this many in this many seconds, so a looping agent cannot flood
# the database.
MCP_CREATE_MAX = 10
MCP_CREATE_WINDOW_SECONDS = 600


def user_data_dir(platform: str = sys.platform, environ: dict[str, str] | None = None) -> Path:
    """Where the installed desktop app keeps its database and log, for the current user."""
    environ = os.environ if environ is None else environ
    home = Path(environ.get("HOME") or environ.get("USERPROFILE") or Path.home())
    if platform == "win32":
        base = environ.get("LOCALAPPDATA")
        return (Path(base) if base else home / "AppData" / "Local") / "AwaitDecision MCP"
    if platform == "darwin":
        return home / "Library" / "Application Support" / "AwaitDecision MCP"
    base = environ.get("XDG_DATA_HOME")
    return (Path(base) if base else home / ".local" / "share") / "awaitdecision-mcp"


def default_db_path() -> Path:
    # A frozen build (PyInstaller) runs from a read-only install folder, so its data lives with the user.
    if getattr(sys, "frozen", False):
        return user_data_dir() / "questions.db"
    return PROJECT_DIR / "data" / "questions.db"


@dataclass(frozen=True)
class Settings:
    db_path: Path = field(default_factory=default_db_path)
    allowed_hosts: tuple[str, ...] = DEFAULT_ALLOWED_HOSTS
    mcp_write: bool = True
    # None: the token file sits next to the database.
    token_path: Path | None = None

    @classmethod
    def from_env(cls) -> "Settings":
        env = os.environ.get
        hosts = env("AWAITDECISION_ALLOWED_HOSTS", "")
        return cls(
            db_path=Path(env("AWAITDECISION_DB_PATH")) if env("AWAITDECISION_DB_PATH") else cls().db_path,
            allowed_hosts=tuple(h.strip().lower() for h in hosts.split(",") if h.strip()) or DEFAULT_ALLOWED_HOSTS,
            mcp_write=env("AWAITDECISION_MCP_WRITE", "1").strip().lower() not in ("0", "false", "no", "off"),
        )

    @property
    def mcp_token_path(self) -> Path:
        return self.token_path or self.db_path.parent / TOKEN_FILE_NAME

    @property
    def db_url(self) -> str:
        self.db_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        return f"sqlite:///{self.db_path}"
