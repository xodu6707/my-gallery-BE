@echo off
setlocal
"%USERPROFILE%\AppData\Local\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI\.venv\Scripts\python.exe" -B "%~dp0start_gallery.py"
if errorlevel 1 pause
