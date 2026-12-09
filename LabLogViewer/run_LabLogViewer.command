#!/bin/bash
# LabLogViewer 1.1.0 test build (source) - first run installs packages into .venv here
cd "$(dirname "$0")" || exit 1
if [ ! -x ".venv/bin/python" ]; then
  PY=""
  for c in python3.12 /opt/homebrew/bin/python3.12 /usr/local/bin/python3.12 /Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12 python3; do
    if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
  done
  if [ -z "$PY" ]; then
    echo "找不到 Python 3.12。請到 python.org 安裝後再執行一次。"
    read -r -p "按 Enter 關閉…" _; exit 1
  fi
  echo "第一次執行：建立 .venv 並安裝套件（需要網路，約 3–10 分鐘）…"
  "$PY" -m venv .venv || { read -r -p "建立 .venv 失敗，按 Enter 關閉…" _; exit 1; }
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r requirements.txt || { read -r -p "安裝套件失敗，按 Enter 關閉…" _; exit 1; }
fi
.venv/bin/python main.py "$@"
status=$?
if [ $status -ne 0 ]; then read -r -p "程式結束代碼 $status，按 Enter 關閉…" _; fi
