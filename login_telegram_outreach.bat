@echo off
setlocal
cd /d "%~dp0"
title Telegram Outreach Account Login Helper
color 0B

if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
)

set "PY_EXE=python"
if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" (
    set "PY_EXE=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
)

"%PY_EXE%" -u -m telegram_engine.outreach_login
pause

