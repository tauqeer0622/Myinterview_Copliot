@echo off
setlocal
cd /d "%~dp0"
title LinkedIn Copilot Interactive Login Helper
color 0B

echo ============================================================
echo   LinkedIn Copilot Engine: Interactive Login Helper
echo ============================================================
echo.

set PYTHONUNBUFFERED=1

if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
)

set "PY_EXE=python"
if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" (
    set "PY_EXE=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
)

"%PY_EXE%" -u linkedin_engine/login.py
if %errorlevel% neq 0 (
    echo.
    echo [ERROR] Process exited with error code %errorlevel%.
)
echo.
pause

