@echo off
rem Starts the video generator and opens it in the browser. Settings here apply to this window only.
title Video Generator - keep this window open
curl.exe -s -o nul --max-time 2 http://127.0.0.1:8190/credits && goto open
set "TEMP=C:\AI-Video\tmp"
set "TMP=C:\AI-Video\tmp"
cd /d C:\AI-Video
C:\AI-Video\venv\Scripts\python.exe -u app\server.py
if errorlevel 1 pause
exit /b
:open
start "" http://127.0.0.1:8190
