@echo off
chcp 65001 >nul
title Super Drive Map Scanner - HTML Explorer
cd /d "%~dp0"
call "%~dp0_ensure_env.bat"
if errorlevel 1 (
    pause
    exit /b 1
)
".venv\Scripts\python.exe" main.py --html
if errorlevel 1 pause
