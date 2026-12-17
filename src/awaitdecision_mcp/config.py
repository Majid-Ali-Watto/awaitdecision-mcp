"""Settings read from the environment, and the fixed limits the app is built around.

Environment variables:

- ``AWAITDECISION_DB_PATH``: the SQLite database file. Default: ``data/questions.db`` in the project folder.
- ``AWAITDECISION_ALLOWED_HOSTS``: comma-separated host names the app answers to.
  Default: ``localhost,127.0.0.1,[::1]``. Requests with another ``Host`` header are refused, which blocks
  DNS-rebinding attacks from web pages.
- ``AWAITDECISION_MCP_WRITE``: ``1`` keeps the MCP tool that saves questions, ``create_question``; ``0`` (or
  ``false``, ``no``, ``off``) removes it, leaving MCP read-only. Default: ``1``.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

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

DEFAULT_ALLOWED_HOSTS = ("localhost", "127.0.0.1", "[::1]")
# The MCP tool that saves questions takes at most this many in this many seconds, so a looping agent cannot flood
# the database.
MCP_CREATE_MAX = 10
MCP_CREATE_WINDOW_SECONDS = 600


@dataclass(frozen=True)
class Settings:
    db_path: Path = field(default_factory=lambda: PROJECT_DIR / "data" / "questions.db")
    allowed_hosts: tuple[str, ...] = DEFAULT_ALLOWED_HOSTS
    mcp_write: bool = True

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
    def db_url(self) -> str:
        self.db_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        return f"sqlite:///{self.db_path}"
