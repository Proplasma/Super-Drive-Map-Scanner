@echo off
chcp 65001 >nul
title Super Drive Map Scanner
cd /d "%~dp0"
".venv\Scripts\python.exe" main.py
if errorlevel 1 pause
