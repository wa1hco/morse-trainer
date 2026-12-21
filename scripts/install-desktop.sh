#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Adds Morse Trainer to the app menu and, when there is a desktop, an icon.

set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=common.sh
source "$ROOT/scripts/common.sh"
setup_environment "$ROOT"

icon_src="$ROOT/morse_trainer/resources/morse-trainer.png"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
apps="$data/applications"
icon_dir="$data/icons/hicolor/256x256/apps"
mkdir -p "$apps" "$icon_dir"
cp "$icon_src" "$icon_dir/morse-trainer.png"
icon_path="$icon_dir/morse-trainer.png"
chmod +x "$ROOT/scripts/morse-trainer"

cat >"$apps/morse-trainer.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Morse Trainer
GenericName=CW Trainer
Comment=Practice copying Morse code by ear
Exec=$ROOT/scripts/morse-trainer
Icon=$icon_path
Terminal=false
Categories=Education;
Keywords=Morse;CW;Ham;Radio;Amateur;Koch;
StartupWMClass=morse-trainer
StartupNotify=true
EOF

desktop_dir="$(xdg-user-dir DESKTOP 2>/dev/null || true)"
if [[ -z "$desktop_dir" || ! -d "$desktop_dir" ]]; then
  if [[ -d "$HOME/Desktop" ]]; then
    desktop_dir="$HOME/Desktop"
  else
    desktop_dir=""
  fi
fi

message="Morse Trainer is ready. Open it from the applications menu."
if [[ -n "$desktop_dir" ]]; then
  cp "$apps/morse-trainer.desktop" "$desktop_dir/Morse Trainer.desktop"
  chmod +x "$desktop_dir/Morse Trainer.desktop"
  if command -v gio >/dev/null 2>&1; then
    gio set "$desktop_dir/Morse Trainer.desktop" metadata::trusted true 2>/dev/null || true
  fi
  message="Morse Trainer is ready. Open it from the applications menu, or double-click the Morse Trainer icon on your desktop."
fi

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$apps" >/dev/null 2>&1 || true
fi

friendly_info "$message"
