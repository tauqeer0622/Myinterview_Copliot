@echo off
title Discord Login Helper - MyInterview Copilot
echo ============================================================
echo   Opening Discord Login Browser
echo   Please log in with your credentials or Discord Mobile QR
echo   Cookies will be saved in: browser_data\discord_profile
echo ============================================================
python -m discord_engine.login
pause

