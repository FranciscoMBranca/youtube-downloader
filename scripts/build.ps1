# Gera dist\YT Downloader (PyInstaller) e installer\YT_Downloader_Setup.exe (Inno Setup)
param([switch]$SkipInstaller)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

if (@("ffmpeg", "aria2c", "deno") | Where-Object { -not (Test-Path "bin\$_.exe") }) { & "$PSScriptRoot\setup_bin.ps1" }
if (-not (Test-Path "app.ico")) { python make_icon.py }

python -m PyInstaller --noconfirm --clean --onedir --windowed --name "YT Downloader" `
    --icon app.ico --add-data "app.ico;." `
    --collect-all customtkinter --collect-all yt_dlp --collect-all yt_dlp_ejs `
    --hidden-import Cryptodome --hidden-import mutagen --hidden-import brotli --hidden-import websockets `
    --exclude-module numpy --exclude-module matplotlib --exclude-module pandas --exclude-module scipy `
    yt_downloader.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller falhou" }
Copy-Item bin "dist\YT Downloader\bin" -Recurse -Force

if ($SkipInstaller) { return }
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "C:\Program Files (x86)\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup não encontrado (winget install JRSoftware.InnoSetup)" }

# Caminho curto: o Inno Setup falha com caminhos muito longos
$tmp = Join-Path $env:TEMP "ytbuild_short"
if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
New-Item -ItemType Directory $tmp | Out-Null
robocopy dist "$tmp\dist" /E /NFL /NDL /NJH /NJS /NP | Out-Null
Copy-Item installer.iss, app.ico $tmp
Push-Location $tmp
& $iscc /Q installer.iss
Pop-Location
New-Item -ItemType Directory -Force "$root\installer" | Out-Null
Copy-Item "$tmp\installer\YT_Downloader_Setup.exe" "$root\installer\" -Force
Write-Host "Instalador: $root\installer\YT_Downloader_Setup.exe"
