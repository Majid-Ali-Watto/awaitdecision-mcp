# Running AwaitDecision MCP as a desktop app (Linux)

AwaitDecision MCP is a web app: a Python server on `http://localhost:8077` and a UI in the browser. On Linux it can be set up to feel like a desktop app, so it needs no terminal or editor:

- the **server** runs in the background as a systemd user service and starts when you log in;
- **AwaitDecision MCP** in the applications menu opens the UI in its own window;
- an **icon in the top bar** opens the UI and starts, restarts or stops the server.

## Requirements

- The app installed: `make install`.
- A desktop with a StatusNotifierItem tray. On GNOME that is the AppIndicator extension, which Ubuntu enables by default (`gnome-extensions list --enabled` shows `ubuntu-appindicators@ubuntu.com`). KDE has one built in.
- The system Python with PyGObject and libdbusmenu: `sudo apt install python3-gi gir1.2-dbusmenu-glib-0.4`. The installer checks this and says so if they are missing.
- Optional: Chrome, Chromium, Edge or Brave, to open the UI in an app window of its own. Without one, it opens in the default browser.

## Install

Stop any server you started yourself (`make run`, `make dev`), because the service needs port 8077, then:

```bash
make desktop-install
```

That runs [`desktop/linux/install.sh`](../desktop/linux/install.sh), which:

1. writes the service and enables it, then starts it (unless the port is taken, in which case it starts at your next login);
2. adds the launcher to the applications menu (search for "AwaitDecision MCP", or pin it to the dock);
3. adds the top-bar icon to the apps that start at login, and starts it now.

Running it again is safe: it overwrites its files with fresh copies. Run it again after you move the project folder, because the files it writes contain the folder's path.

To use another port: `make desktop-install PORT=9000`.

## Uninstall

```bash
make desktop-uninstall
```

This stops and removes the service, the launcher and the top-bar icon. The database in `data/` is not touched.

## Using it

| To | Do |
| --- | --- |
| Open the UI | Click the top-bar icon, or choose **Open AwaitDecision MCP** in its menu, or start **AwaitDecision MCP** from the applications menu |
| See if the server runs | Open the top-bar menu: it says "Server: running" or "Server: stopped" (checked every 5 seconds) |
| Start, restart or stop the server | The top-bar menu, or `systemctl --user start\|restart\|stop awaitdecision-mcp` |
| Load new code after a change or `git pull` | **Restart server** in the menu, or `systemctl --user restart awaitdecision-mcp` |
| Remove the icon for now | **Hide icon until next login** in the menu; the server keeps running |
| Bring the icon back | Log out and in, or run `desktop/linux/awaitdecision-mcp-tray &` |

If you start a server by hand while the service is stopped (`make dev` to work on the code), the menu says "Server: running (started outside this menu)" and only opens it; stop that server and start the service again when you are done.

## Logs

The server's output, which a terminal would show after `make run` (each request, warnings, errors and tracebacks), goes to the systemd journal:

```bash
make logs                                         # follow the log live, like a terminal; Ctrl+C to stop
make status                                       # running or not, since when, and the last lines
journalctl --user -u awaitdecision-mcp -n 200        # the last 200 lines
journalctl --user -u awaitdecision-mcp --since today
journalctl --user -u awaitdecision-mcp -p warning    # warnings and errors only
```

If the server does not start, `make status` shows why: often port 8077 already in use, or `.venv` missing after a fresh clone (run `make install`). After ten starts in a minute systemd stops trying; fix the cause, then `systemctl --user reset-failed awaitdecision-mcp` and start it again.

The top-bar icon writes little. To see its messages, run it in a terminal instead:

```bash
pkill -f awaitdecision-mcp-tray
desktop/linux/awaitdecision-mcp-tray     # Ctrl+C to stop; start it again in the background afterwards
```

## What is installed where

| File | What it is |
| --- | --- |
| `~/.config/systemd/user/awaitdecision-mcp.service` | The service: runs `.venv/bin/awaitdecision-mcp --host 127.0.0.1 --port 8077` in the project folder, restarts it if it crashes |
| `~/.local/share/applications/awaitdecision-mcp.desktop` | The launcher in the applications menu; runs `awaitdecision-mcp-tray --open` |
| `~/.config/autostart/awaitdecision-mcp-tray.desktop` | Starts the top-bar icon at login |
| `~/.local/share/icons/hicolor/scalable/apps/awaitdecision-mcp*.svg` | The app icon (launcher, browser tab) and the one-colour top-bar icon, copied from `desktop/icons/`. The top bar paints every shape of a tray icon in one colour, so the top-bar icon is a single solid shape with the question mark cut out |

The scripts stay in the project:

- [`desktop/linux/install.sh`](../desktop/linux/install.sh) writes the files above (`--uninstall` removes them). If `~/.local/share/icons/hicolor` has an `icon-theme.cache`, it rebuilds it: the desktop looks icons up only through that cache, so a stale one shows a generic icon in the applications menu.
- [`desktop/linux/awaitdecision-mcp-tray`](../desktop/linux/awaitdecision-mcp-tray) is the top-bar icon. It uses the system Python, not the app's `.venv`, and talks to the top bar over D-Bus (StatusNotifierItem, with the menu exported by libdbusmenu). With `--open` it does not show an icon: it starts the service if nothing answers on the port, waits for it, opens the UI and exits. Only one icon runs at a time; starting a second one exits at once.

## Without the desktop setup

Everything still works from a terminal: `make run`, then `make open` or <http://localhost:8077>.
