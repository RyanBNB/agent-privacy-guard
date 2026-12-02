@echo off
setlocal EnableExtensions EnableDelayedExpansion

echo ========================================================
echo   Agent Privacy Guard - Windows Installer
echo ========================================================
echo.
echo Please choose installation target(s):
echo   [1] Antigravity (~/.gemini/skills + workflows)
echo   [2] OpenCode    (~/.config/opencode/skills)
echo   [3] Codex       (~/.codex/skills)
echo   [4] All of the above (Antigravity + OpenCode + Codex) [Default]
echo.

set "CHOICE="
if /i "%~1"=="--all" set "CHOICE=4"
if /i "%~1"=="/all" set "CHOICE=4"
if not defined CHOICE set /p "CHOICE=Enter choice [1-4, default 4]: "
if "%CHOICE%"=="" set "CHOICE=4"

set "REPO_DIR=%~dp0"
set "SRC_SKILL=%REPO_DIR%skills\privacy-guard"
set "SRC_WF=%REPO_DIR%workflows\privacy-guard.md"

if not exist "%SRC_SKILL%\ui.py" (
    echo [ERROR] Cannot find "%SRC_SKILL%\ui.py". Run install.bat from the repo root.
    pause
    exit /b 1
)

set "INSTALL_AGY=0"
set "INSTALL_OC=0"
set "INSTALL_CODEX=0"

if "%CHOICE%"=="1" set "INSTALL_AGY=1"
if "%CHOICE%"=="2" set "INSTALL_OC=1"
if "%CHOICE%"=="3" set "INSTALL_CODEX=1"
if "%CHOICE%"=="4" (
    set "INSTALL_AGY=1"
    set "INSTALL_OC=1"
    set "INSTALL_CODEX=1"
)

if "%INSTALL_AGY%%INSTALL_OC%%INSTALL_CODEX%"=="000" (
    echo [ERROR] Invalid selection: %CHOICE%
    pause
    exit /b 1
)

set "TASK_SCRIPT="

if "%INSTALL_AGY%"=="1" (
    echo.
    echo [1/3] Installing for Antigravity...
    set "AGY_SKILL_1=%USERPROFILE%\.gemini\skills\privacy-guard"
    set "AGY_SKILL_2=%USERPROFILE%\.gemini\config\skills\privacy-guard"
    set "AGY_WF_DIR=%USERPROFILE%\.gemini\workflows"
    if not exist "!AGY_SKILL_1!" mkdir "!AGY_SKILL_1!"
    if not exist "!AGY_SKILL_2!" mkdir "!AGY_SKILL_2!"
    if not exist "!AGY_WF_DIR!" mkdir "!AGY_WF_DIR!"
    copy /y "%SRC_SKILL%\ui.py" "!AGY_SKILL_1!\ui.py" >nul
    copy /y "%SRC_SKILL%\launch.bat" "!AGY_SKILL_1!\launch.bat" >nul
    copy /y "%SRC_SKILL%\open_chrome.ps1" "!AGY_SKILL_1!\open_chrome.ps1" >nul
    copy /y "%SRC_SKILL%\SKILL.md" "!AGY_SKILL_1!\SKILL.md" >nul
    copy /y "%SRC_SKILL%\SKILL.md" "!AGY_SKILL_2!\SKILL.md" >nul
    copy /y "%SRC_WF%" "!AGY_WF_DIR!\privacy-guard.md" >nul
    set "TASK_SCRIPT=!AGY_SKILL_1!\open_chrome.ps1"
    echo       Installed to "!AGY_SKILL_1!" and "!AGY_WF_DIR!"
)

if "%INSTALL_OC%"=="1" (
    echo.
    echo [2/3] Installing for OpenCode...
    set "OC_SKILL=%USERPROFILE%\.config\opencode\skills\privacy-guard"
    if not exist "!OC_SKILL!" mkdir "!OC_SKILL!"
    copy /y "%SRC_SKILL%\ui.py" "!OC_SKILL!\ui.py" >nul
    copy /y "%SRC_SKILL%\launch.bat" "!OC_SKILL!\launch.bat" >nul
    copy /y "%SRC_SKILL%\open_chrome.ps1" "!OC_SKILL!\open_chrome.ps1" >nul
    copy /y "%SRC_SKILL%\SKILL.md" "!OC_SKILL!\SKILL.md" >nul
    if not defined TASK_SCRIPT set "TASK_SCRIPT=!OC_SKILL!\open_chrome.ps1"
    echo       Installed to "!OC_SKILL!"
)

if "%INSTALL_CODEX%"=="1" (
    echo.
    echo [3/3] Installing for Codex...
    set "CODEX_SKILL=%USERPROFILE%\.codex\skills\privacy-guard"
    if not exist "!CODEX_SKILL!" mkdir "!CODEX_SKILL!"
    copy /y "%SRC_SKILL%\ui.py" "!CODEX_SKILL!\ui.py" >nul
    copy /y "%SRC_SKILL%\launch.bat" "!CODEX_SKILL!\launch.bat" >nul
    copy /y "%SRC_SKILL%\open_chrome.ps1" "!CODEX_SKILL!\open_chrome.ps1" >nul
    copy /y "%SRC_SKILL%\SKILL.md" "!CODEX_SKILL!\SKILL.md" >nul
    if not defined TASK_SCRIPT set "TASK_SCRIPT=!CODEX_SKILL!\open_chrome.ps1"
    echo       Installed to "!CODEX_SKILL!"
)

echo.
echo Registering interactive Windows Scheduled Task (PrivacyGuardOpenChrome)...
schtasks /create /tn "PrivacyGuardOpenChrome" /tr "powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File \"%TASK_SCRIPT%\"" /sc ONCE /st 00:00 /sd 12/31/2099 /it /f >nul 2>&1
if errorlevel 1 (
    echo [WARN] Scheduled task registration failed. You can still launch the UI directly via launch.bat.
) else (
    echo [OK] Scheduled task "PrivacyGuardOpenChrome" registered successfully.
)

echo.
echo ========================================================
echo   Installation Complete!
echo   - In Antigravity: type /privacy-guard
echo   - Or double-click launch.bat to open http://127.0.0.1:18888/
echo ========================================================
echo.
if /i not "%~1"=="--all" if /i not "%~1"=="/all" pause
endlocal
