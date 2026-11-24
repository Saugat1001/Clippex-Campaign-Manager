@echo off
title Clippex Campaign Manager Bot
cd /d "%~dp0"

:: Activate virtual environment if present
if exist venv\Scripts\activate (
    echo Activating Python virtual environment...
    call venv\Scripts\activate
)

:loop
echo ===================================================
echo [%date% %time%] Starting Clippex Bot...
echo ===================================================

python -m bot.main

echo.
echo ===================================================
echo [%date% %time%] Bot stopped or crashed!
echo Restarting in 5 seconds... (Press Ctrl+C to stop)
echo ===================================================
timeout /t 5
goto loop
