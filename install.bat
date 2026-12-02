@echo off
setlocal EnableExtensions DisableDelayedExpansion

set "SRC_SKILL=%~dp0skills\privacy-guard"
set "SRC_WF=%~dp0workflows\privacy-guard.md"
set "CHOICE_NUM="
set "TASK_SCRIPT="
if /i "%~1"=="--all" set "CHOICE_NUM=4"
if /i "%~1"=="/all" set "CHOICE_NUM=4"
if not defined CHOICE_NUM (
    echo Agent Privacy Guard - Windows Installer
    echo [1] Antigravity   [2] OpenCode   [3] Codex   [4] All
    choice /c 1234 /n /m "Select installation target: "
    if errorlevel 5 goto failed
    if errorlevel 4 set "CHOICE_NUM=4"
    if not errorlevel 4 if errorlevel 3 set "CHOICE_NUM=3"
    if not errorlevel 3 if errorlevel 2 set "CHOICE_NUM=2"
    if not errorlevel 2 if errorlevel 1 set "CHOICE_NUM=1"
)
if not defined CHOICE_NUM goto failed

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SRC_SKILL%\open_chrome.ps1" -Check
if errorlevel 1 goto failed

if "%CHOICE_NUM%"=="1" call :install_antigravity
if errorlevel 1 goto failed
if "%CHOICE_NUM%"=="2" call :install_skill "%USERPROFILE%\.config\opencode\skills\privacy-guard"
if errorlevel 1 goto failed
if "%CHOICE_NUM%"=="3" call :install_skill "%USERPROFILE%\.codex\skills\privacy-guard"
if errorlevel 1 goto failed
if "%CHOICE_NUM%"=="4" (
    call :install_antigravity
    if errorlevel 1 goto failed
    call :install_skill "%USERPROFILE%\.config\opencode\skills\privacy-guard"
    if errorlevel 1 goto failed
    call :install_skill "%USERPROFILE%\.codex\skills\privacy-guard"
    if errorlevel 1 goto failed
)

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%TASK_SCRIPT%" -Register
if errorlevel 1 (
    echo [WARN] Scheduled task registration failed. Use launch.bat in an installed skill directory.
) else (
    echo [OK] Scheduled task PrivacyGuardOpenChrome registered.
)
echo [OK] Skill files installed. Double-click launch.bat to open the panel.
if /i not "%~1"=="--all" if /i not "%~1"=="/all" pause
exit /b 0

:install_antigravity
call :install_skill "%USERPROFILE%\.gemini\skills\privacy-guard"
if errorlevel 1 exit /b 1
set "AGY_CONFIG=%USERPROFILE%\.gemini\config\skills\privacy-guard"
set "AGY_WF_DIR=%USERPROFILE%\.gemini\workflows"
if not exist "%AGY_CONFIG%\." mkdir "%AGY_CONFIG%"
if not exist "%AGY_WF_DIR%\." mkdir "%AGY_WF_DIR%"
copy /y "%SRC_SKILL%\SKILL.md" "%AGY_CONFIG%\SKILL.md" >nul || exit /b 1
copy /y "%SRC_WF%" "%AGY_WF_DIR%\privacy-guard.md" >nul || exit /b 1
exit /b 0

:install_skill
if not exist "%~1\." mkdir "%~1"
if not exist "%~1\." exit /b 1
for %%F in (ui.py launch.bat open_chrome.ps1 SKILL.md) do (
    copy /y "%SRC_SKILL%\%%F" "%~1\%%F" >nul || exit /b 1
)
if not defined TASK_SCRIPT set "TASK_SCRIPT=%~1\open_chrome.ps1"
echo [OK] Installed "%~1"
exit /b 0

:failed
echo [ERROR] Installation did not complete. Check the diagnostic above.
if /i not "%~1"=="--all" if /i not "%~1"=="/all" pause
exit /b 1
