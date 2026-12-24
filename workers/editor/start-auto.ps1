param([int]$Port=8189, [string]$ComfyRoot="$env:USERPROFILE\AppData\Local\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI")
$ErrorActionPreference='Stop'
$root=[IO.Path]::GetFullPath("$PSScriptRoot\..\..\..\.smoke\comfy")
$dest="$root/models/gallery-depth"
if (!(Test-Path "$dest/model.safetensors")) {
    New-Item -ItemType Directory -Force $dest | Out-Null
    foreach ($f in 'config.json','preprocessor_config.json','model.safetensors') {
        Invoke-WebRequest "https://huggingface.co/depth-anything/Depth-Anything-V2-Small-hf/resolve/5426e4f0f36572d16453bbda7a8389317b1bef99/$f" -OutFile "$dest/$f"
    }
}
if ((Get-FileHash "$dest/model.safetensors").Hash -ne '3152477ce0d8d6978d76b995120de97cb5b928701fd0f817769f59e249a16b70') { throw 'Depth model hash mismatch' }
$workflows="$root/user/default/workflows"
New-Item -ItemType Directory -Force $workflows,"$root/input","$root/custom_nodes" | Out-Null
Copy-Item "$PSScriptRoot/gallery_auto.py" "$root/custom_nodes/gallery_auto.py"
if (!(Test-Path "$workflows/Gallery-Auto.json")) {
    Copy-Item "$PSScriptRoot/../../workflows/comfyui/Gallery-Auto.json" $workflows
}
Push-Location $ComfyRoot
try {
    & ".venv/Scripts/python.exe" main.py --listen 127.0.0.1 --port $Port --offline --disable-auto-launch --disable-all-custom-nodes --whitelist-custom-nodes gallery_auto.py --base-directory $root --user-directory "$root/user" --cache-none
    if ($LASTEXITCODE) {throw 'ComfyUI stopped'}
} finally { Pop-Location }
