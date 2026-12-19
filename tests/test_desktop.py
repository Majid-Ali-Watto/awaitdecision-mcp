"""The installed desktop app: where its data lives, and the helpers of the Windows tray app."""

import sys
from pathlib import Path

from awaitdecision_mcp import config, desktop
from awaitdecision_mcp.config import Settings, user_data_dir


def test_user_data_dir_per_platform():
    assert user_data_dir("linux", {"HOME": "/home/u"}) == Path("/home/u/.local/share/awaitdecision-mcp")
    assert user_data_dir("linux", {"HOME": "/home/u", "XDG_DATA_HOME": "/x"}) == Path("/x/awaitdecision-mcp")
    assert user_data_dir("win32", {"USERPROFILE": "C:/Users/u", "LOCALAPPDATA": "C:/L"}) == Path(
        "C:/L/AwaitDecision MCP"
    )
    assert user_data_dir("win32", {"USERPROFILE": "C:/Users/u"}) == Path("C:/Users/u/AppData/Local/AwaitDecision MCP")
    assert user_data_dir("darwin", {"HOME": "/Users/u"}) == Path(
        "/Users/u/Library/Application Support/AwaitDecision MCP"
    )


def test_frozen_build_keeps_its_database_in_the_user_data_dir(monkeypatch, tmp_path):
    monkeypatch.delenv("AWAITDECISION_DB_PATH", raising=False)
    assert Settings.from_env().db_path == config.PROJECT_DIR / "data" / "questions.db"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert Settings.from_env().db_path.parent == user_data_dir()
    monkeypatch.setenv("AWAITDECISION_DB_PATH", str(tmp_path / "other.db"))
    assert Settings.from_env().db_path == tmp_path / "other.db"  # the variable still wins


def test_app_browser_on_windows_prefers_edge(tmp_path):
    edge = tmp_path / "x86" / "Microsoft/Edge/Application/msedge.exe"
    chrome = tmp_path / "pf" / "Google/Chrome/Application/chrome.exe"
    for path in (edge, chrome):
        path.parent.mkdir(parents=True)
        path.touch()
    env = {"ProgramFiles(x86)": str(tmp_path / "x86"), "ProgramFiles": str(tmp_path / "pf")}
    assert desktop.find_app_browser("win32", env) == str(edge)
    edge.unlink()
    assert desktop.find_app_browser("win32", env) == str(chrome)
    assert desktop.find_app_browser("win32", {}) is None


def test_wait_until_up_gives_up_when_the_server_thread_ends():
    assert desktop.wait_until_up("http://127.0.0.1:9", timeout=5, alive=lambda: False) is False


def test_tray_icon_is_bundled():
    assert (desktop.resource_dir() / "awaitdecision-mcp.ico").is_file()
