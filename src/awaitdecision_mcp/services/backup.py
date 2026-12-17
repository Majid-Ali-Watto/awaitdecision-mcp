"""Copies of the database: one taken automatically when the app starts, and ``make backup`` for a manual one.

Automatic copies are named ``auto-*.db`` and only the newest BACKUP_KEEP are kept. Manual copies (``questions-*.db``)
are never removed. SQLite's backup API copies a consistent database even while the app is writing to it.
"""

import argparse
import contextlib
import os
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

from awaitdecision_mcp.config import BACKUP_KEEP, BACKUP_MIN_HOURS


def backup_dir_for(db_path: Path) -> Path:
    return db_path.parent / "backups"


def restrict_to_owner(db_path: Path) -> None:
    """Makes the database, its WAL files and its folder readable by their owner only: the questions can hold
    internal details, and other users of the machine have no reason to read them."""
    with contextlib.suppress(OSError):
        os.chmod(db_path.parent, 0o700)
    for path in (db_path, db_path.with_name(db_path.name + "-wal"), db_path.with_name(db_path.name + "-shm")):
        with contextlib.suppress(FileNotFoundError, PermissionError):
            os.chmod(path, 0o600)


def copy_database(db_path: Path, target: Path) -> Path:
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Created owner-only before any data is written into it.
    os.close(os.open(target, os.O_CREAT | os.O_WRONLY, 0o600))
    source = sqlite3.connect(db_path)
    dest = sqlite3.connect(target)
    try:
        source.backup(dest)
    finally:
        dest.close()
        source.close()
    restrict_to_owner(target)
    return target


def auto_backup(db_path: Path, now: datetime | None = None) -> Path | None:
    """Copies the database unless it is empty or the last automatic copy is recent; then keeps the newest ones.

    Restarts closer together than BACKUP_MIN_HOURS (for example ``make dev`` reloading) do not each take a copy.
    """
    if not db_path.is_file() or db_path.stat().st_size == 0:
        return None
    now = now or datetime.now()
    folder = backup_dir_for(db_path)
    existing = sorted(folder.glob("auto-*.db"))
    if existing and now - datetime.fromtimestamp(existing[-1].stat().st_mtime) < timedelta(hours=BACKUP_MIN_HOURS):
        return None
    made = copy_database(db_path, folder / f"auto-{now:%Y%m%d-%H%M%S}.db")
    for old in sorted(folder.glob("auto-*.db"))[:-BACKUP_KEEP]:
        old.unlink()
    return made


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Copy the AwaitDecision MCP database to a timestamped file.")
    parser.add_argument("database", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args(argv)
    if not args.database.is_file():
        sys.exit(f"No database at {args.database}")
    print(f"Saved {copy_database(args.database, args.folder / f'questions-{datetime.now():%Y%m%d-%H%M%S}.db')}")


if __name__ == "__main__":
    main()
