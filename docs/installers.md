# Installers: .deb (Linux) and .exe (Windows)

Both installers carry the app frozen with its own Python by PyInstaller ([`packaging/awaitdecision-mcp.spec`](../packaging/awaitdecision-mcp.spec)), so the machine needs nothing else. The installed app keeps each user's data in their own folder, not in a project folder:

| System | Database, backups, log |
| --- | --- |
| Linux | `~/.local/share/awaitdecision-mcp/` (or `$XDG_DATA_HOME/awaitdecision-mcp/`) |
| Windows | `%LOCALAPPDATA%\AwaitDecision MCP\` (log: `awaitdecision-mcp.log`) |

The MCP token (`mcp-token`, owner-only) is kept in the same folder. `AWAITDECISION_DB_PATH` still overrides it. The server listens on `http://localhost:8077`, MCP at `/mcp` (with the bearer token), as when it runs from the source.

## Building

| Installer | How | Result |
| --- | --- | --- |
| .deb | `make deb` (Docker, Debian 12: runs on Debian 12+ and Ubuntu 24.04+) or `make deb-local` (this machine's glibc and newer) | `dist/awaitdecision-mcp_<version>_amd64.deb` |
| both | GitHub Actions, workflow **Desktop packages** ([`desktop-packages.yml`](../.github/workflows/desktop-packages.yml)): run it from the Actions tab, or push a tag `v<version>` to also attach both to a GitHub release | the run's artifacts `deb` (built on Ubuntu 22.04, so it also runs there) and `windows` |

PyInstaller cannot build for another system, so the Windows installer is built on a Windows runner: the workflow freezes the app, checks that the frozen server answers, then builds `AwaitDecision-MCP-Setup-<version>.exe` with Inno Setup ([`packaging/windows/awaitdecision-mcp.iss`](../packaging/windows/awaitdecision-mcp.iss)). On a Windows machine the same two steps work by hand:

```powershell
uv sync --group desktop
uv run pyinstaller --noconfirm packaging/awaitdecision-mcp.spec
iscc /DAppVersion=0.2.0 packaging\windows\awaitdecision-mcp.iss
```

The version comes from `pyproject.toml`; raise it there for a new release.

## Linux (.deb)

```bash
sudo apt install ./awaitdecision-mcp_0.2.0_amd64.deb
```

It installs:

| Path | What |
| --- | --- |
| `/opt/awaitdecision-mcp/` | the frozen server, and the top-bar script with its icons (`desktop/`) |
| `/usr/bin/awaitdecision-mcp` | the server command (`--host`, `--port`) |
| `/usr/lib/systemd/user/awaitdecision-mcp.service` | the server as a user service, enabled for every user (`systemctl --global enable`) |
| `/usr/share/applications/awaitdecision-mcp.desktop` | **AwaitDecision MCP** in the applications menu: starts the service if needed and opens the UI |
| `/etc/xdg/autostart/awaitdecision-mcp-tray.desktop` | the top-bar icon at login |
| `/usr/share/icons/hicolor/scalable/apps/` | the icons |

To register the MCP server with an AI tool, the token is needed: `awaitdecision-mcp token` prints it with the configs (see the README, AI tools). Update an earlier install of the .deb by installing the new one, then `systemctl --user restart awaitdecision-mcp`; the token is created on that start.

The service starts at the next login; until then, opening **AwaitDecision MCP** from the applications menu starts it. The top-bar icon needs a desktop with a StatusNotifierItem tray (on GNOME the AppIndicator extension, which Ubuntu enables by default; KDE has one built in) and `python3-gi` and `gir1.2-dbusmenu-glib-0.4`, which apt installs. With Chrome, Chromium, Edge or Brave installed, the UI opens in an app window of its own; otherwise in the default browser.

| To | Do |
| --- | --- |
| Open the UI | Click the top-bar icon, or **Open AwaitDecision MCP** in its menu, or **AwaitDecision MCP** in the applications menu |
| See if the server runs | The top-bar menu says "Server: running" or "Server: stopped" (checked every 5 seconds) |
| Start, restart or stop the server | The top-bar menu, or `systemctl --user start\|restart\|stop awaitdecision-mcp` |
| Remove the icon for now | **Hide icon until next login** in its menu; the server keeps running |
| Bring the icon back | Log out and in, or run `/opt/awaitdecision-mcp/desktop/linux/awaitdecision-mcp-tray &` |

If you start a server by hand while the service is stopped (`make dev` to work on the code), the menu says "Server: running (started outside this menu)" and only opens it. Note that `make run` and `make dev` use the project's `data/questions.db`, not the installed app's database.

The server's output goes to the systemd journal: `make logs` follows it, `make status` shows whether it runs, and `journalctl --user -u awaitdecision-mcp -p warning` shows warnings and errors only. If it does not start, `make status` says why (often port 8077 already in use). After ten starts in a minute systemd stops trying; fix the cause, then `systemctl --user reset-failed awaitdecision-mcp` and start it again.

Remove it with `sudo apt remove awaitdecision-mcp`: this stops the users' servers and icons; their data stays in their home folders.

To move a database from the project (`data/questions.db`) to the installed app, stop the service, copy it to `~/.local/share/awaitdecision-mcp/questions.db`, and start the service again.

## Windows (.exe)

Run `AwaitDecision-MCP-Setup-<version>.exe`. It installs for the current user, without administrator rights, in `%LOCALAPPDATA%\Programs\AwaitDecision MCP`, and adds **AwaitDecision MCP** to the Start menu. The option *Start the server when I sign in* (on by default) adds it to the startup apps with `--background`, so MCP clients find the server without the window being open. Windows is not told about the publisher (the installer is not signed), so SmartScreen may ask to confirm: *More info* → *Run anyway*.

**AwaitDecision MCP.exe** runs the server itself and puts an icon in the notification area:

- starting it opens the UI in an Edge (or Chrome, Brave) app window, else in the default browser; starting it again while it runs only opens the UI;
- the icon: a double click, or **Open AwaitDecision MCP**, opens the UI; **Quit** stops the server;
- if port 8077 is taken by another program, it says so and exits.

Uninstall it from *Settings → Apps*; this stops it first. The data in `%LOCALAPPDATA%\AwaitDecision MCP` is kept.

The same tray app runs from the source on any system, to try it: `uv sync --group desktop`, then `uv run awaitdecision-mcp-desktop`.
