@echo off
title Autonomous Discord Harvester - MyInterview Copilot
color 0B
echo ==============================================================================
echo                 Discord Member & Lead Harvester Runner
echo                 Adaptive Prefix Search Tree + Intent Listener
echo ==============================================================================
echo.
cd /d "%~dp0"
python -m discord_engine.agent %*
echo.
pause

