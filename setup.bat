@echo off
chcp 65001 >nul
title Super Drive Map Scanner - Setup
cd /d "%~dp0"
call "%~dp0_ensure_env.bat"
if errorlevel 1 (
    pause
    exit /b 1
)
echo.
echo [OK] Moi truong da san sang! Ban co the mo SuperDriveMap.bat de bat dau.
pause
