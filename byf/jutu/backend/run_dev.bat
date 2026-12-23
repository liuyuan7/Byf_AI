@echo off
rem ============================================================
rem  BYF JuTu - backend launcher
rem  This file is intentionally ASCII-only: cmd.exe reads batch
rem  files by byte offset, and multi-byte characters make it lose
rem  its place and execute a truncated line. All logic lives in
rem  bootstrap.py, which prints proper Chinese output.
rem ============================================================
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PYTHONIOENCODING=utf-8"
set "PYTHONUTF8=1"

set "PYEXE="
where python >nul 2>nul
if not errorlevel 1 set "PYEXE=python"
if not defined PYEXE (
    where py >nul 2>nul
    if not errorlevel 1 set "PYEXE=py -3"
)
if not defined PYEXE goto :nopython

%PYEXE% "%~dp0bootstrap.py" %*
set "RC=%errorlevel%"
if not "%RC%"=="0" (
    echo.
    echo   Failed with exit code %RC%.
    if /i not "%~1"=="--check" (
        echo   Press any key to close.
        pause >nul
    )
)
exit /b %RC%

:nopython
echo.
echo   [X] Python not found.
echo       Install Python 3.10+ and tick "Add python.exe to PATH".
echo       https://www.python.org/downloads/windows/
echo.
pause
exit /b 1
