@echo off
rem Starts ComfyUI for this PC only. Settings here apply to this window only.
rem Open http://127.0.0.1:8188 in a browser. Press Ctrl+C here to stop.
set "TEMP=C:\AI-Video\tmp"
set "TMP=C:\AI-Video\tmp"
set "HF_HOME=C:\AI-Video\hf-cache"
set "PIP_CACHE_DIR=C:\AI-Video\pip-cache"
cd /d C:\AI-Video\ComfyUI
C:\AI-Video\venv\Scripts\python.exe -u main.py --listen 127.0.0.1 --port 8188 --cuda-device 0 --disable-all-custom-nodes --offline --disable-auto-launch
