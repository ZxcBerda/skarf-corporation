@echo off
setlocal
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo First start: preparing the local Python environment...
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
  if errorlevel 1 (
    echo Installation failed. See the message above.
    pause
    exit /b 1
  )
)
".venv\Scripts\python.exe" -m skarfnet %*
exit /b %errorlevel%
