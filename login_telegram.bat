@echo off
title Telegram MTProto Authentication
color 0B
echo ==============================================================================
echo                 Telegram MTProto Account Authentication
echo ==============================================================================
echo.
echo Connecting to Telegram MTProto Gateway...
echo.
python -m telegram_engine.login
echo.
pause

