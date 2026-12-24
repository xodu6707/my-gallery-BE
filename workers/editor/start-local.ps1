param(
    [string]$ComfyRoot = "$env:LOCALAPPDATA\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI",
    [ValidateRange(1, 65535)][int]$Port = 8189
)
$ErrorActionPreference = 'Stop'
$python = Join-Path $ComfyRoot '.venv\Scripts\python.exe'
if (!(Test-Path $python)) { throw 'Specify the ComfyUI folder containing .venv with -ComfyRoot.' }
if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {
    throw "Port $Port is already in use. Check http://127.0.0.1:$Port/"
}
$root = [IO.Path]::GetFullPath("$PSScriptRoot\..\..\..\.smoke\comfy")
$workflows = "$root\user\default\workflows"
New-Item -ItemType Directory -Force -Path $workflows, "$root\input" | Out-Null
if (!(Test-Path "$workflows\Gallery-Warm.json")) {
    Copy-Item "$PSScriptRoot\..\..\workflows\comfyui\Gallery-Warm.json" $workflows
}
Push-Location $ComfyRoot
try {
    & $python main.py --listen 127.0.0.1 --port $Port --offline --disable-auto-launch --disable-all-custom-nodes --base-directory $root --user-directory "$root\user"
    if ($LASTEXITCODE -ne 0) { throw "ComfyUI exited with code $LASTEXITCODE" }
} finally {
    Pop-Location
}
