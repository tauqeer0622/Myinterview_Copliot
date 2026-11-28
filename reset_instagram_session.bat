@echo off
title Reset Instagram Session - MyInterview Copilot
color 0C

echo =================================================================
echo   MyInterview Copilot - Reset Instagram Session Cache
echo =================================================================
echo.
echo Closing any lingering Chrome browser processes...
taskkill /F /IM chrome.exe >nul 2>&1
timeout /t 2 /nobreak >nul

echo Cleaning corrupted Instagram browser checkpoint cache...
if exist "instagram_engine\browser_data" (
    rmdir /S /Q "instagram_engine\browser_data"
    echo [OK] Cache cleared successfully.
) else (
    echo [INFO] No cached browser session found.
)

echo.
echo =================================================================
echo   Done! You can now run login_instagram.bat for a fresh login.
echo =================================================================
pause

