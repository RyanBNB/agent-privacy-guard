@echo off
setlocal EnableExtensions

echo ========================================================
echo   Agent Privacy Guard - Windows Uninstaller
echo ========================================================
echo.

echo Stopping any running Privacy Guard server on port 18888...
powershell -NoProfile -Command "try { Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:18888/api/shutdown' -TimeoutSec 2 | Out-Null } catch {}; Get-NetTCPConnection -LocalPort 18888 -ErrorAction SilentlyContinue | ForEach-Object { if ($_.OwningProcess -gt 0) { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue } }" >nul 2>&1

echo Removing Windows Scheduled Task (PrivacyGuardOpenChrome)...
schtasks /delete /tn "PrivacyGuardOpenChrome" /f >nul 2>&1

for %%D in (
    "%USERPROFILE%\.gemini\skills\privacy-guard"
    "%USERPROFILE%\.gemini\config\skills\privacy-guard"
    "%USERPROFILE%\.config\opencode\skills\privacy-guard"
    "%USERPROFILE%\.codex\skills\privacy-guard"
) do (
    if exist %%D (
        echo Removing %%D ...
        rmdir /s /q %%D
    )
)

if exist "%USERPROFILE%\.gemini\workflows\privacy-guard.md" (
    echo Removing "%USERPROFILE%\.gemini\workflows\privacy-guard.md" ...
    del /f /q "%USERPROFILE%\.gemini\workflows\privacy-guard.md"
)

echo.
echo [DONE] Privacy Guard skill, workflow, and scheduled task removed.
echo.
echo Note: Your existing config files (.geminiignore, GEMINI.md, opencode.json,
echo       ~/.codex/AGENTS.md, ~/.codex/config.toml) and backups in
echo       "%USERPROFILE%\.gemini\privacy-guard-backups" were preserved safely.
echo.
if /i not "%~1"=="--yes" if /i not "%~1"=="/y" pause
endlocal
