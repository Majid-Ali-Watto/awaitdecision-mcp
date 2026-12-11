#!/usr/bin/env bash
# Adds Open Questions to a Linux desktop, for the current user only:
#   - a systemd user service that runs the server and starts with the session,
#   - an "Open Questions" launcher in the applications menu (pin it to the dock if you like),
#   - an icon in the top bar, started at login, to open the UI and start or stop the server.
# Usage: install.sh [--uninstall]. PORT (default 8077) must match the port the app runs on.
set -euo pipefail

PORT="${PORT:-8077}"
URL="http://localhost:$PORT"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TRAY="$ROOT/desktop/linux/open-questions-tray"
SERVER="$ROOT/.venv/bin/open-questions"

UNIT="$HOME/.config/systemd/user/open-questions.service"
LAUNCHER="$HOME/.local/share/applications/open-questions.desktop"
AUTOSTART="$HOME/.config/autostart/open-questions-tray.desktop"
ICONS="$HOME/.local/share/icons/hicolor/scalable/apps"

# An icon theme with an icon-theme.cache is looked up through that cache only, so a stale one hides new icons.
refresh_icon_cache() {
  local theme="$HOME/.local/share/icons/hicolor"
  if [[ -f "$theme/icon-theme.cache" ]]; then
    if command -v gtk-update-icon-cache >/dev/null; then
      gtk-update-icon-cache --force --ignore-theme-index --quiet "$theme"
    else
      gtk4-update-icon-cache --force --ignore-theme-index --quiet "$theme"
    fi
  fi
}

if [[ "${1:-}" == "--uninstall" ]]; then
  systemctl --user disable --now open-questions.service 2>/dev/null || true
  pkill -f "^/usr/bin/python3 .*open-questions-tray( |$)" || true
  rm -f "$UNIT" "$LAUNCHER" "$AUTOSTART" "$ICONS/open-questions.svg" "$ICONS/open-questions-symbolic.svg"
  refresh_icon_cache
  systemctl --user daemon-reload
  echo "Removed the service, launcher and top-bar icon. The database in data/ is untouched."
  exit 0
fi

if [[ ! -x "$SERVER" ]]; then
  echo "The app is not installed yet: run 'make install' first." >&2
  exit 1
fi
if ! /usr/bin/python3 -c "import gi; gi.require_version('Dbusmenu', '0.4')" 2>/dev/null; then
  echo "The top-bar icon needs PyGObject and libdbusmenu-glib:" >&2
  echo "  sudo apt install python3-gi gir1.2-dbusmenu-glib-0.4" >&2
  exit 1
fi

mkdir -p "$(dirname "$UNIT")" "$(dirname "$LAUNCHER")" "$(dirname "$AUTOSTART")" "$ICONS"
cp "$ROOT/desktop/icons/open-questions.svg" "$ROOT/desktop/icons/open-questions-symbolic.svg" "$ICONS/"
refresh_icon_cache

cat > "$UNIT" <<EOF
[Unit]
Description=Open Questions server
StartLimitIntervalSec=60
StartLimitBurst=10

[Service]
WorkingDirectory=$ROOT
ExecStart="$SERVER" --host 127.0.0.1 --port $PORT
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
EOF

cat > "$LAUNCHER" <<EOF
[Desktop Entry]
Type=Application
Name=Open Questions
Comment=Questions, suggestions and improvements waiting on a decision
Exec="$TRAY" --url $URL --open
Icon=open-questions
Terminal=false
Categories=Office;
Keywords=questions;decisions;suggestions;improvements;
EOF

cat > "$AUTOSTART" <<EOF
[Desktop Entry]
Type=Application
Name=Open Questions (top bar)
Comment=Top-bar icon for Open Questions
Exec="$TRAY" --url $URL
Icon=open-questions
Terminal=false
NoDisplay=true
X-GNOME-Autostart-enabled=true
EOF

chmod +x "$TRAY"
systemctl --user daemon-reload
systemctl --user enable open-questions.service >/dev/null
systemctl --user reset-failed open-questions.service 2>/dev/null || true
update-desktop-database "$(dirname "$LAUNCHER")" 2>/dev/null || true

if systemctl --user is-active --quiet open-questions.service; then
  systemctl --user restart open-questions.service
elif (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; then
  echo "Port $PORT is already in use (a server started with 'make run'?)."
  echo "The service starts at the next login; or stop that server and run: systemctl --user start open-questions"
else
  systemctl --user start open-questions.service
fi

# Replace a running top-bar icon, so it picks up changes.
if pkill -f "^/usr/bin/python3 .*open-questions-tray( |$)"; then
  for _ in {1..50}; do pgrep -f "^/usr/bin/python3 .*open-questions-tray( |$)" >/dev/null || break; sleep 0.1; done
fi
setsid "$TRAY" --url "$URL" >/dev/null 2>&1 < /dev/null &
echo "Installed. Open Questions is in the applications menu and the top bar."
