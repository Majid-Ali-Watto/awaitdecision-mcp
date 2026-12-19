#!/usr/bin/env bash
# Builds dist/awaitdecision-mcp_<version>_<arch>.deb: the frozen server, a systemd user service, a launcher in the
# applications menu and the top-bar icon. Needs uv and dpkg-deb. `make deb` runs this in an older Debian container,
# so the package also runs on older systems (a frozen build needs a glibc at least as old as the one it was built on).
# Usage: build-deb.sh [OUT_DIR]   (default: dist/)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT="$(mkdir -p "${1:-$ROOT/dist}" && cd "${1:-$ROOT/dist}" && pwd)"
VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' "$ROOT/pyproject.toml" | head -1)"
ARCH="$(dpkg --print-architecture)"
WORK="$ROOT/build/deb"
PKG="$WORK/root"
APP=/opt/awaitdecision-mcp

# A venv of its own, so the build never changes the project's .venv.
export UV_PROJECT_ENVIRONMENT="$ROOT/build/venv-package"

rm -rf "${WORK:?}"
mkdir -p "$WORK"
cd "$ROOT"
uv sync --frozen --group desktop --no-dev --quiet
uv run --frozen --no-sync pyinstaller --noconfirm --log-level WARN \
  --workpath "$WORK/pyinstaller" --distpath "$WORK/dist" packaging/awaitdecision-mcp.spec

install -d "$PKG/DEBIAN" "$PKG$APP/desktop/linux" "$PKG$APP/desktop/icons" "$PKG/usr/bin" \
  "$PKG/usr/lib/systemd/user" "$PKG/usr/share/applications" "$PKG/etc/xdg/autostart" \
  "$PKG/usr/share/icons/hicolor/scalable/apps" "$PKG/usr/share/doc/awaitdecision-mcp"
cp -a "$WORK/dist/awaitdecision-mcp/." "$PKG$APP/"
install -m 755 desktop/linux/awaitdecision-mcp-tray "$PKG$APP/desktop/linux/"
install -m 644 desktop/icons/*.svg "$PKG$APP/desktop/icons/"
install -m 644 desktop/icons/*.svg "$PKG/usr/share/icons/hicolor/scalable/apps/"
install -m 644 LICENSE "$PKG/usr/share/doc/awaitdecision-mcp/copyright"
ln -s "$APP/awaitdecision-mcp" "$PKG/usr/bin/awaitdecision-mcp"

cat > "$PKG/usr/lib/systemd/user/awaitdecision-mcp.service" <<EOF
[Unit]
Description=AwaitDecision MCP server
StartLimitIntervalSec=60
StartLimitBurst=10

[Service]
WorkingDirectory=%h
ExecStart=$APP/awaitdecision-mcp --host 127.0.0.1 --port 8077
Environment=AWAITDECISION_MCP_WRITE=1
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
EOF

cat > "$PKG/usr/share/applications/awaitdecision-mcp.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=AwaitDecision MCP
Comment=Questions, suggestions and improvements waiting on a decision
Exec=$APP/desktop/linux/awaitdecision-mcp-tray --open
Icon=awaitdecision-mcp
Terminal=false
Categories=Office;
Keywords=questions;decisions;suggestions;improvements;
EOF

cat > "$PKG/etc/xdg/autostart/awaitdecision-mcp-tray.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=AwaitDecision MCP (top bar)
Comment=Top-bar icon for AwaitDecision MCP
Exec=$APP/desktop/linux/awaitdecision-mcp-tray
Icon=awaitdecision-mcp
Terminal=false
NoDisplay=true
X-GNOME-Autostart-enabled=true
EOF

cat > "$PKG/DEBIAN/control" <<EOF
Package: awaitdecision-mcp
Version: $VERSION
Architecture: $ARCH
Maintainer: Majid Ali <Majid-Ali-Watto@users.noreply.github.com>
Section: utils
Priority: optional
Installed-Size: $(du -sk "$PKG" | cut -f1)
Depends: systemd, python3, python3-gi, gir1.2-dbusmenu-glib-0.4, xdg-utils
Recommends: libnotify-bin
Description: Questions that need a decision before code can change
 A local web app and MCP server (http://localhost:8077) that keeps questions,
 suggestions and improvements waiting on another person or team. The server
 runs as a systemd user service; the UI opens from the applications menu or
 the top-bar icon. Each user's data is in ~/.local/share/awaitdecision-mcp.
EOF

# The service is enabled for every user (it starts at their next login); the launcher starts it at once if needed.
cat > "$PKG/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = configure ]; then
  systemctl --global enable awaitdecision-mcp.service >/dev/null 2>&1 || true
  gtk-update-icon-cache --force --quiet /usr/share/icons/hicolor >/dev/null 2>&1 || true
  update-desktop-database -q /usr/share/applications >/dev/null 2>&1 || true
fi
EOF

# Users' running servers and icons are stopped on removal; their data stays in their home folders.
cat > "$PKG/DEBIAN/prerm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = remove ]; then
  systemctl --global disable awaitdecision-mcp.service >/dev/null 2>&1 || true
  pkill -f '^/usr/bin/python3 /opt/awaitdecision-mcp/desktop/linux/awaitdecision-mcp-tray' >/dev/null 2>&1 || true
  pkill -f '^/opt/awaitdecision-mcp/awaitdecision-mcp ' >/dev/null 2>&1 || true
fi
EOF

cat > "$PKG/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = remove ] || [ "$1" = purge ]; then
  gtk-update-icon-cache --force --quiet /usr/share/icons/hicolor >/dev/null 2>&1 || true
  update-desktop-database -q /usr/share/applications >/dev/null 2>&1 || true
fi
EOF
chmod 755 "$PKG/DEBIAN/postinst" "$PKG/DEBIAN/prerm" "$PKG/DEBIAN/postrm"
# Not group-writable, whatever the umask of the build: rwx for executables and folders, r for the rest.
chmod -R u=rwX,go=rX "$PKG"

DEB="$OUT/awaitdecision-mcp_${VERSION}_${ARCH}.deb"
dpkg-deb --root-owner-group -Zxz --build "$PKG" "$DEB" >/dev/null
echo "Built $DEB"
