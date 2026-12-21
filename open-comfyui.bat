@echo off
rem Opens ComfyUI in the browser, starting it first if it is not running.
title Opening ComfyUI
set "URL=http://127.0.0.1:8188"
curl.exe -s -o nul --max-time 2 %URL%/system_stats && goto open
echo Starting ComfyUI. Your browser will open when it is ready...
start "ComfyUI - keep this window open" C:\AI-Video\start-comfyui.bat
set /a tries=0
:wait
ping -n 2 127.0.0.1 >nul
curl.exe -s -o nul --max-time 2 %URL%/system_stats && goto open
set /a tries+=1
if %tries% lss 120 goto wait
echo ComfyUI did not start. Look at the other black window for the error.
pause
exit /b 1
:open
start "" %URL%
exit /b 0
