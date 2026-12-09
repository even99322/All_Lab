@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv 2>/dev/null || python -m venv .venv
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)
echo Running the tests (about 1 hour). Your own LabLogViewerData is not touched: a temporary folder is used.
set "LLV_TMP=%TEMP%\LabLogViewer-test-%RANDOM%"
mkdir "%LLV_TMP%"
set "USERPROFILE=%LLV_TMP%"
set "HOME=%LLV_TMP%"
set "APPDATA=%LLV_TMP%\AppData\Roaming"
set "LOCALAPPDATA=%LLV_TMP%\AppData\Local"
set "LABLOGVIEWER_PREFS_FILE=%LLV_TMP%\prefs.json"
set "QT_QPA_PLATFORM=offscreen"
".venv\Scripts\python.exe" -m pytest -q -p no:cacheprovider tests > test_result.txt 2>&1
findstr /R "passed failed FAILED" test_result.txt
echo Full output: test_result.txt
pause
