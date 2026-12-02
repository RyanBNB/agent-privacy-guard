@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0open_chrome.ps1"
if errorlevel 1 (
    echo [ERROR] Privacy Guard could not start. See the message above.
    pause
    exit /b 1
)
