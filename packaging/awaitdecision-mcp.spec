# PyInstaller spec: freezes the app with its own Python, so the installers need nothing else installed.
#   uv run --group desktop pyinstaller --noconfirm packaging/awaitdecision-mcp.spec
# Linux: dist/awaitdecision-mcp/awaitdecision-mcp, the server (run by the systemd user service of the .deb).
# Windows: dist/AwaitDecision MCP/AwaitDecision MCP.exe, the tray app that runs the server (desktop.py).
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent
WINDOWS = sys.platform == "win32"
NAME = "AwaitDecision MCP" if WINDOWS else "awaitdecision-mcp"
ENTRY = "desktop_entry.py" if WINDOWS else "server_entry.py"

# uvicorn imports the app from a string ("awaitdecision_mcp.main:create_app") and its protocols by name, which
# PyInstaller cannot see, so the packages are collected whole.
hidden = (
    collect_submodules("awaitdecision_mcp")
    + collect_submodules("uvicorn")
    + collect_submodules("mcp", filter=lambda name: not name.startswith("mcp.cli"))  # the CLI needs typer
    + (collect_submodules("pystray") if WINDOWS else [])
)
datas = collect_data_files("awaitdecision_mcp")  # static/: the UI
if WINDOWS:
    datas.append((str(ROOT / "desktop" / "icons" / "awaitdecision-mcp.ico"), "icons"))

a = Analysis(
    [str(Path(SPECPATH) / ENTRY)],
    pathex=[str(ROOT / "src")],
    hiddenimports=hidden,
    datas=datas,
    excludes=["tkinter", "pytest", "IPython"] + ([] if WINDOWS else ["PIL", "pystray"]),
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=NAME,
    console=not WINDOWS,
    icon=str(ROOT / "desktop" / "icons" / "awaitdecision-mcp.ico") if WINDOWS else None,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name=NAME, upx=False)
