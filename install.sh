#!/usr/bin/env bash
# Instala Lumin: dependencias + lanzador "Lumin" en el menú de KDE.
set -e
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> Dependencias (pacman)"
sudo pacman -S --needed python-pyqt6 python-vdf pacman-contrib flatpak gamemode mangohud

echo "==> Lanzador"
mkdir -p ~/.local/share/applications
cat > ~/.local/share/applications/lumin.desktop <<EOF
[Desktop Entry]
Type=Application
Name=Lumin
Comment=Mantenimiento de CachyOS: limpieza, actualizaciones y modo gaming
Exec=python3 "$DIR/gui.py"
Path=$DIR
Icon=$DIR/icon.png
Terminal=false
Categories=System;Utility;
StartupWMClass=lumin
EOF
update-desktop-database ~/.local/share/applications 2>/dev/null || true

echo "==> Listo. Busca \"Lumin\" en el lanzador de aplicaciones."
