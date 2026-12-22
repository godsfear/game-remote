@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Install Game Remote dependencies in .venv first. See docs\tracking.md
    pause
    exit /b 1
)
echo Game Remote - Tracking Lab
".venv\Scripts\python.exe" tools\tracking_lab.py %*
if errorlevel 1 pause
