@echo off
setlocal
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "EDITOR_HOME=%~dp0"
set /p "GALLERY_ORIGIN=Gallery origin (https://your-domain) > "
if not defined GALLERY_ORIGIN exit /b 1
powershell.exe -NoProfile -Command "& (Join-Path $env:USERPROFILE 'AppData/Local/Comfy-Desktop/ComfyUI-Installs/ComfyUI/ComfyUI/.venv/Scripts/python.exe') -B (Join-Path $env:EDITOR_HOME 'gallery_worker.py') $env:GALLERY_ORIGIN"
pause
