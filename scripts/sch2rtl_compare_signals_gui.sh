#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PY="$REPO_ROOT/scripts/compare_signals.py"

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
    zenity --file-selection --save --confirm-overwrite --title="$title" --filename=sch-rtl-report.md 2>/dev/null || true
  elif command -v kdialog >/dev/null 2>&1; then
    kdialog --getsavefilename "${HOME}/sch-rtl-report.md" "$title" 2>/dev/null || true
  else
    echo "" >&2
    exit 1
  fi
}

sch_dir="$(pick_dir "选择 Altium 原理图目录 (--sch-dir)")"
if [[ -z "$sch_dir" ]]; then
  exit 0
fi

rtl_dir="$(pick_dir "选择 Verilog 源码目录 (--rtl-dir)")"
if [[ -z "$rtl_dir" ]]; then
  exit 0
fi

out_path="$(pick_save "保存比对报告 (Markdown)")"
if [[ -z "$out_path" ]]; then
  exit 0
fi

if ! python3 "$PY" --sch-dir "$sch_dir" --rtl-dir "$rtl_dir" --xdc --output "$out_path"; then
  if command -v zenity >/dev/null 2>&1; then
    zenity --error --text="比对失败。请检查目录与 Python 依赖（如 olefile）。" 2>/dev/null || true
  fi
  exit 1
fi

if command -v zenity >/dev/null 2>&1; then
  zenity --info --text="已写入：\n$out_path" 2>/dev/null || true
fi
