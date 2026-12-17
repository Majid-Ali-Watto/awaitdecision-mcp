"""The database on disk: backups, file permissions, and databases made by older versions."""

import os
import sqlite3
import stat
from dataclasses import replace
from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from awaitdecision_mcp.config import BACKUP_KEEP as AUTO_KEEP
from awaitdecision_mcp.main import create_app
from awaitdecision_mcp.services.backup import auto_backup


def test_startup_backs_up_the_database_and_keeps_the_newest(tmp_path, settings):
    db = tmp_path / "questions.db"
    with TestClient(create_app(settings, db_url=f"sqlite:///{db}")) as client:
        client.post("/api/projects", json={"name": "Alpha"})
    backups = tmp_path / "backups"
    assert not backups.exists()  # the database was empty when the app started

    with TestClient(create_app(settings, db_url=f"sqlite:///{db}")):
        pass
    assert len(list(backups.glob("auto-*.db"))) == 1
    with TestClient(create_app(settings, db_url=f"sqlite:///{db}")):
        pass
    assert len(list(backups.glob("auto-*.db"))) == 1  # restarted within the hour: no second copy

    (backups / "questions-20200101-000000.db").write_bytes(b"manual")
    start = datetime(2030, 1, 1)
    for hour in range(AUTO_KEEP + 3):
        made = auto_backup(db, start + timedelta(hours=hour))
        moment = (start + timedelta(hours=hour)).timestamp()
        os.utime(made, (moment, moment))
    assert len(list(backups.glob("auto-*.db"))) == AUTO_KEEP
    assert (backups / "questions-20200101-000000.db").exists()  # manual copies are never removed


def test_database_and_backups_are_owner_only(tmp_path, settings):
    db = tmp_path / "data" / "questions.db"
    with TestClient(create_app(replace(settings, db_path=db))):
        pass
    with TestClient(create_app(replace(settings, db_path=db))):  # the second start takes a backup
        pass
    assert stat.S_IMODE(db.stat().st_mode) == 0o600
    assert stat.S_IMODE(db.parent.stat().st_mode) == 0o700
    backups = list((db.parent / "backups").glob("auto-*.db"))
    assert backups and all(stat.S_IMODE(b.stat().st_mode) == 0o600 for b in backups)


def test_a_database_from_an_older_version_gets_the_new_columns(tmp_path, settings):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as db:
        db.executescript(
            """
            CREATE TABLE questions (id INTEGER PRIMARY KEY, title VARCHAR(300) NOT NULL, context TEXT NOT NULL,
              status VARCHAR(20) NOT NULL, priority VARCHAR(10) NOT NULL, asked_to VARCHAR(120) NOT NULL,
              decision TEXT NOT NULL, source VARCHAR(20) NOT NULL, created_at DATETIME NOT NULL,
              updated_at DATETIME NOT NULL, done_at DATETIME);
            INSERT INTO questions VALUES (1, 'Old question', '', 'open', 'normal', '', '', 'user',
              '2026-12-01 10:00:00', '2026-12-01 10:00:00', NULL);
            """
        )
    with TestClient(create_app(settings, db_url=f"sqlite:///{path}")) as client:
        old = client.get("/api/questions/1").json()
        assert (old["title"], old["repo_path"], old["branch"], old["due_date"]) == ("Old question", "", "", None)
        assert client.delete("/api/questions/1").status_code == 204  # the new deleted_at column works
