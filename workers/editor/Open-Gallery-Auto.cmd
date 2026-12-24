@echo off
setlocal
powershell.exe -NoProfile -Command "try { $r = Invoke-RestMethod 'http://127.0.0.1:8189/object_info/GalleryAuto' -TimeoutSec 4; if ($r.GalleryAuto) {exit 0}; exit 2 } catch {exit 1}"
if errorlevel 2 (
  echo Port 8189 is already used by another workflow. Close it first.
  pause
  exit /b 1
)
if errorlevel 1 (
  start "Gallery Auto - ComfyUI" powershell.exe -NoProfile -File "%~dp0start-auto.ps1"
  powershell.exe -NoProfile -Command "for($i=0;$i -lt 60;$i++){ try{ $r=Invoke-RestMethod 'http://127.0.0.1:8189/object_info/GalleryAuto' -TimeoutSec 3; if ($r.GalleryAuto){ exit 0 } }catch{}; Start-Sleep 2 };exit 1"
  if errorlevel 1 (
    echo Check the Gallery Auto console for startup errors.
    pause
    exit /b 1
  )
)
start "" "http://127.0.0.1:8189/"
