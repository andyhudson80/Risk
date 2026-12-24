@echo off
rem The match server and a public web address, in this one window. Close it to stop everything.
rem The address and key to send to friends are shown here and saved in ADDRESS.txt and KEY.txt.
title Risk match server
cd /d "%~dp0"
if exist "%USERPROFILE%\anaconda3\Scripts\activate.bat" call "%USERPROFILE%\anaconda3\Scripts\activate.bat" "%USERPROFILE%\anaconda3"
if not exist cloudflared.exe (
  echo Downloading the tunnel program - one time only...
  curl -L -o cloudflared.exe https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe
)
python -u host.py
echo.
echo The server has stopped.
pause
