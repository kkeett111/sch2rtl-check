#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PY="$REPO_ROOT/scripts/parse_schdoc.py"

pick_dir() {
  local title="$1"
  if command -v zenity >/dev/null 2>&1; then
    zenity --file-selection --directory --title="$title" 2>/dev/null || true
  elif command -v kdialog >/dev/null 2>&1; then
    kdialog --getexistingdirectory "${HOME}" --title "$title" 2>/dev/null || true
  else
    echo "请安装 zenity 或 kdialog 以使用图形选择目录。" >&2
    exit 1
  fi
}

pick_save() {
  local title="$1"
  if command -v zenity >/dev/null 2>&1; then
    zenity --file-selection --save --confirm-overwrite --title="$title" --filename=signals.json 2>/dev/null || true
  elif command -v kdialog >/dev/null 2>&1; then
    kdialog --getsavefilename "${HOME}/signals.json" "$title" 2>/dev/null || true
  else
    echo "" >&2
    exit 1
  fi
}

sch_path="$(pick_dir "选择 SchDoc 文件或所在目录")"
if [[ -z "$sch_path" ]]; then
  exit 0
fi

out_path="$(pick_save "保存信号列表 (JSON)")"
if [[ -z "$out_path" ]]; then
  exit 0
fi

if ! python3 "$PY" "$sch_path" --group --format json --output "$out_path"; then
  if command -v zenity >/dev/null 2>&1; then
    zenity --error --text="解析失败。请确认已安装 olefile：\npip install olefile" 2>/dev/null || true
  fi
  exit 1
fi

if command -v zenity >/dev/null 2>&1; then
  zenity --info --text="已写入：\n$out_path" 2>/dev/null || true
fi
