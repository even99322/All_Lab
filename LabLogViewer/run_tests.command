#!/bin/bash
cd "$(dirname "$0")" || exit 1
if [ ! -x ".venv/bin/python" ]; then
  PY=$(command -v python3.12 || command -v python3)
  "$PY" -m venv .venv && .venv/bin/python -m pip install --upgrade pip && .venv/bin/python -m pip install -r requirements.txt
fi
echo "執行測試（約 1 小時）。用暫存資料夾，不會動到你的 LabLogViewerData。"
LLV_TMP=$(mktemp -d "${TMPDIR:-/tmp}/LabLogViewer-test-XXXXXX")
HOME="$LLV_TMP" LABLOGVIEWER_PREFS_FILE="$LLV_TMP/prefs.json" QT_QPA_PLATFORM=offscreen \
  .venv/bin/python -m pytest -q -p no:cacheprovider tests > test_result.txt 2>&1
grep -E "passed|failed|FAILED" test_result.txt | tail -20
echo "完整結果：test_result.txt"
read -r -p "按 Enter 關閉…" _
