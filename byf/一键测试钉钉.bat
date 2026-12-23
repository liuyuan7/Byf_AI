@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 聚途平台 - 钉钉发送测试
where python >nul 2>nul
if errorlevel 1 (
    echo.
    echo [错误] 没找到 python 命令。
    echo        请先确认已安装 Python 并勾选了 "Add Python to PATH"，
    echo        或在命令行里用 py dingtalk_send.py 运行。
    echo.
    pause
    exit /b 1
)
python dingtalk_send.py
echo.
pause
