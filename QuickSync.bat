@echo off
chcp 65001 >nul
title Super Drive Map Scanner - Quick Sync
cd /d "%~dp0"
".venv\Scripts\python.exe" main.py --sync
echo.
pause
