@echo off
title Bridge Discord bot
cd /d "%~dp0"
set PY=py -3
%PY% -V >nul 2>&1 || set PY=python
%PY% -V >nul 2>&1 || (echo Python is not installed. Get it from https://www.python.org/downloads/ and run this again. & pause & exit /b 1)
%PY% -c "import discord; assert discord.version_info >= (2, 4)" >nul 2>&1 || %PY% -m pip install --user --upgrade "discord.py>=2.4,<3" || (echo Could not install discord.py. & pause & exit /b 1)
%PY% bridge_bot.py %*
:loop
if %errorlevel%==0 exit /b 0
if %errorlevel%==3 (pause & exit /b 3)
echo Starting again in 10 s...
timeout /t 10 /nobreak >nul
%PY% bridge_bot.py
goto loop
