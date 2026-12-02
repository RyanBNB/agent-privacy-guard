@echo off
setlocal EnableExtensions

echo ========================================================
echo   Agent Privacy Guard - Windows Uninstaller
echo ========================================================
echo.

echo Checking for a running Privacy Guard session...
set "LAUNCHER=%~dp0skills\privacy-guard\open_chrome.ps1"
if not exist "%LAUNCHER%" goto failed
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%LAUNCHER%" -Stop
if errorlevel 1 (
    echo [WARN] Could not verify or stop the session. Close the panel manually if it is still running.
)

echo Removing Windows Scheduled Task (PrivacyGuardOpenChrome)...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%LAUNCHER%" -Unregister
if errorlevel 1 goto failed

for %%D in (
    "%USERPROFILE%\.gemini\skills\privacy-guard"
    "%USERPROFILE%\.gemini\config\skills\privacy-guard"
    "%USERPROFILE%\.config\opencode\skills\privacy-guard"
    "%USERPROFILE%\.codex\skills\privacy-guard"
) do (
    if exist %%D (
        echo Removing installed files in %%D ...
        for %%F in (ui.py launch.bat open_chrome.ps1 SKILL.md) do (
            if exist "%%~D\%%F" del /q "%%~D\%%F"
            if exist "%%~D\%%F" goto failed
        )
        rmdir %%D 2>nul
    )
)

if exist "%USERPROFILE%\.gemini\workflows\privacy-guard.md" (
    echo Removing "%USERPROFILE%\.gemini\workflows\privacy-guard.md" ...
    del /f /q "%USERPROFILE%\.gemini\workflows\privacy-guard.md"
    if exist "%USERPROFILE%\.gemini\workflows\privacy-guard.md" goto failed
)

echo.
echo [DONE] Privacy Guard skill, workflow, and scheduled task removed.
echo.
echo Note: Your profiles, existing config files (.geminiignore, GEMINI.md, opencode.json,
echo       ~/.codex/AGENTS.md, ~/.codex/config.toml) and backups in
echo       "%USERPROFILE%\.gemini\privacy-guard-backups" were preserved safely.
echo.
if /i not "%~1"=="--yes" if /i not "%~1"=="/y" pause
exit /b 0

:failed
echo [ERROR] Uninstallation did not complete. Check the diagnostic above.
if /i not "%~1"=="--yes" if /i not "%~1"=="/y" pause
exit /b 1
