@echo off
setlocal
cd /d "%~dp0"
title MyInterview Copilot Command Center Dashboard
color 0A

echo ============================================================
echo   MyInterview Copilot: Launching Web Dashboard
echo   URL: http://localhost:8080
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

start "" http://localhost:8080
"%PY_EXE%" -u main.py
if %errorlevel% neq 0 (
    echo.
    echo [ERROR] Process exited with error code %errorlevel%.
)
echo.
pause

