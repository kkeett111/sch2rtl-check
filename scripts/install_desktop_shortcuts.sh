#!/usr/bin/env bash
# Install two sch2rtl-check desktop entries into the user's applications menu.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
APPS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"

mkdir -p "$APPS_DIR"
chmod +x "$REPO_ROOT/scripts/sch2rtl_parse_schdoc_gui.sh"
chmod +x "$REPO_ROOT/scripts/sch2rtl_compare_signals_gui.sh"

escape_sed() { printf '%s' "$1" | sed 's/[\\/&|]/\\&/g'; }
REPO_ESC="$(escape_sed "$REPO_ROOT")"

for name in sch2rtl-parse-schdoc sch2rtl-compare-signals; do
  src="$REPO_ROOT/desktop/${name}.desktop.in"
  dst="$APPS_DIR/${name}.desktop"
  sed "s|__REPO_ROOT__|${REPO_ESC}|g" "$src" >"$dst"
  chmod 644 "$dst"
  echo "Installed: $dst"
done

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APPS_DIR" 2>/dev/null || true
fi

echo "完成。在应用菜单中搜索「解析 SchDoc」或「原理图与 RTL 比对」。"
