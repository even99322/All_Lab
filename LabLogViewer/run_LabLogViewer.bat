@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo LabLogViewer 1.1.0 test build (source) - first run installs packages into .venv here
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv 2>/dev/null || python -m venv .venv
  if not exist ".venv\Scripts\python.exe" (
    echo Python 3.12 not found. Install it from python.org, then run this again.
    pause
    exit /b 1
  )
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)
".venv\Scripts\python.exe" main.py %*
if errorlevel 1 pause
