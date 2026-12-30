#!/usr/bin/env bash
# TB-Guard — Fedora Workstation Installer & Desktop Launcher
# Builds the frontend, installs a local `tb-guard` command in ~/.local/bin,
# and creates a GNOME/KDE desktop menu shortcut (~/.local/share/applications/tb-guard.desktop).
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BIN_DIR="$HOME/.local/bin"
DESKTOP_DIR="$HOME/.local/share/applications"

echo "==> [1/3] Membangun antarmuka TB-Guard..."
npm --prefix "$APP_DIR/web" install --no-audit --no-fund
npm --prefix "$APP_DIR/web" run build

echo "==> [2/3] Membuat perintah launcher di $BIN_DIR/tb-guard..."
mkdir -p "$BIN_DIR" "$DESKTOP_DIR"
cat > "$BIN_DIR/tb-guard" <<EOF
#!/usr/bin/env bash
set -euo pipefail
export PORT="\${PORT:-4790}"
NODE_BIN="\$(command -v node || echo "$(command -v node)")"
"\$NODE_BIN" "$APP_DIR/server/index.mjs" &
SERVER_PID=\$!
trap 'kill \$SERVER_PID 2>/dev/null || true' EXIT INT TERM
sleep 1
xdg-open "http://127.0.0.1:\$PORT" >/dev/null 2>&1 || true
wait \$SERVER_PID
EOF
chmod +x "$BIN_DIR/tb-guard"

echo "==> [3/3] Membuat shortcut aplikasi Fedora di $DESKTOP_DIR/tb-guard.desktop..."
cat > "$DESKTOP_DIR/tb-guard.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=TB-Guard
Comment=Workbench Analisis Resistensi Obat TB (WGS · WHO v3)
Exec=$BIN_DIR/tb-guard
Icon=utilities-terminal
Terminal=false
Categories=Science;Biology;Education;
EOF

echo ""
echo "Selesai! Jalankan TB-Guard dari menu aplikasi Fedora atau ketik: tb-guard"
