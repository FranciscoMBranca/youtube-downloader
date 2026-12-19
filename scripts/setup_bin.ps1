# Obtém ffmpeg (essentials), aria2c e Deno via winget e copia para ..\bin
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$bin = Join-Path $root "bin"
New-Item -ItemType Directory -Force $bin | Out-Null
$pk = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Packages"

function Get-Tool($pattern, $exe, $id) {
    $f = Get-ChildItem (Join-Path $pk $pattern) -Recurse -Filter $exe -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $f) {
        winget install -e --id $id --accept-source-agreements --accept-package-agreements --scope user
        $f = Get-ChildItem (Join-Path $pk $pattern) -Recurse -Filter $exe -ErrorAction SilentlyContinue | Select-Object -First 1
    }
    if (-not $f) { throw "Não foi possível obter $exe" }
    Copy-Item $f.FullName (Join-Path $bin $exe) -Force
    Write-Host "OK: $exe"
}

Get-Tool "Gyan.FFmpeg.Essentials*" "ffmpeg.exe" "Gyan.FFmpeg.Essentials"
Get-Tool "aria2.aria2*" "aria2c.exe" "aria2.aria2"
Get-Tool "DenoLand.Deno*" "deno.exe" "DenoLand.Deno"
