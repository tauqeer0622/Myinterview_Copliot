@echo off
title Test Telegram Scraper
color 0A
echo ==============================================================================
echo                 Testing Telegram Harvester (Sample Scrape)
echo ==============================================================================
echo.
python -m telegram_engine.test_scrape --target leetcode_daily --limit 30
echo.
pause

