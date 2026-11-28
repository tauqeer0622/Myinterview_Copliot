@echo off
title Autonomous Telegram Harvester
color 0E
echo ==============================================================================
echo                 Telegram Member & Lead Harvester Runner
echo ==============================================================================
echo.
python -m telegram_engine.scraper %*
echo.
pause
