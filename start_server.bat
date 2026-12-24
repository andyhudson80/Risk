@echo off
cd /d "%~dp0"
set /p RISKARENA_KEY=Choose a key for your friends to use: 
python -m riskarena.server
pause
