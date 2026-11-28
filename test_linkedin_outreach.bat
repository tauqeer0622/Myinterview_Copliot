@echo off
setlocal
cd /d "%~dp0"
title Test LinkedIn Safeguarded Candidate Outreach
color 0B

echo ============================================================
echo   LinkedIn Copilot Engine: Candidate Outreach Test (Safe)
echo ============================================================
echo.

if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
)

set "PY_EXE=python"
if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" (
    set "PY_EXE=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
)

"%PY_EXE%" -u linkedin_engine/test_outreach.py
echo.
pause

