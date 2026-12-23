@echo off
rem ============================================================
rem  BYF JuTu - frontend dev server (ASCII-only launcher)
rem  Logic lives in npm scripts; this file only finds npm.
rem ============================================================
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "NPMEXE="
where npm >nul 2>nul
if not errorlevel 1 set "NPMEXE=npm.cmd"
if not defined NPMEXE (
    where pnpm >nul 2>nul && set "NPMEXE=pnpm.cmd"
)
if not defined NPMEXE (
    echo.
    echo   [X] npm not found. Install Node.js 18+ from https://nodejs.org/
    echo       Then reopen this window.
    echo.
    pause
    exit /b 1
)

if not exist node_modules (
    echo   First run: installing dependencies, 1-3 minutes...
    call %NPMEXE% install --registry=https://registry.npmmirror.com
    if errorlevel 1 (
        echo   [X] install failed. Check network / proxy, or run manually:
        echo           npm install
        pause
        exit /b 1
    )
)

echo   Starting dev server at http://localhost:5173  (backend must be running: backend\run_dev.bat)
echo   Stop: Ctrl + C
call %NPMEXE% run dev
