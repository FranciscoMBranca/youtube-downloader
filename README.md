# YT Downloader

[English](README.md) | [Português](README.pt.md)

[![Latest release](https://img.shields.io/github/v/release/FranciscoMBranca/youtube-downloader?label=release&color=ef4444)](https://github.com/FranciscoMBranca/youtube-downloader/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/FranciscoMBranca/youtube-downloader/total?color=22c55e)](https://github.com/FranciscoMBranca/youtube-downloader/releases)
[![Build](https://img.shields.io/github/actions/workflow/status/FranciscoMBranca/youtube-downloader/release.yml?label=build)](https://github.com/FranciscoMBranca/youtube-downloader/actions)

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![CustomTkinter](https://img.shields.io/badge/CustomTkinter-desktop%20UI-1f6feb)
![yt-dlp](https://img.shields.io/badge/yt--dlp-download%20engine-ff0000)
![Pillow](https://img.shields.io/badge/Pillow-image%20processing-70b7e5)
![FFmpeg](https://img.shields.io/badge/FFmpeg-media%20processing-007808?logo=ffmpeg&logoColor=white)
![aria2](https://img.shields.io/badge/aria2-multi--connection%20downloads-b31b1b)
![Deno](https://img.shields.io/badge/Deno-JavaScript%20runtime-000000?logo=deno&logoColor=white)
![PyInstaller](https://img.shields.io/badge/PyInstaller-packaging-3572A5)
![Inno Setup](https://img.shields.io/badge/Inno%20Setup-installer-264b77)
![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-release%20workflow-2088FF?logo=githubactions&logoColor=white)
![Windows x64](https://img.shields.io/badge/Windows-x64-0078D6?logo=windows&logoColor=white)

A Windows desktop app for downloading YouTube videos, audio, and playlists.

- Preview video and playlist details, thumbnails, durations, and estimated sizes
- Select individual videos from a playlist
- Download multiple items concurrently with per-file progress
- Resume unfinished downloads after restarting the app
- Retry failed downloads and inspect their error details
- Prevent duplicate items in the queue; optionally skip previously downloaded videos
- Use the standard downloader first for estimated files under 16 MiB; reserve aria2 for larger or unknown files
- Reuse fresh preview metadata when starting a download to avoid repeating the lookup
- Download video at the best available quality, or extract audio as MP3, M4A, OPUS, FLAC, or WAV
- Built with CustomTkinter; includes yt-dlp, FFmpeg, aria2, and Deno in the `bin` folder

Created by [**Francisco Brança**](https://github.com/FranciscoMBranca).

## Run from source

```powershell
pip install -r requirements.txt
.\scripts\setup_bin.ps1      # downloads FFmpeg, aria2, and Deno to bin (via winget)
python yt_downloader.py
```

The bundled Deno runtime enables yt-dlp's JavaScript support for higher-quality YouTube formats.

## Build the executable and installer

```powershell
.\scripts\build.ps1
```

The build produces a portable app in `dist\YT Downloader\` and an installer at
`installer\YT_Downloader_Setup.exe`. Inno Setup 6 is required:
`winget install JRSoftware.InnoSetup`.

Notes:
- Windows has limitations with DLLs in very long paths. The build script creates the installer from a
  short temporary path; install or run the app from a short path if you encounter startup issues.
- The `bin` folder is not stored in Git because it contains large binaries. Recreate it with
  `scripts\setup_bin.ps1`.

## Project files

| File | Purpose |
|---|---|
| `README.pt.md` | Portuguese translation |
| `yt_downloader.py` | Desktop application |
| `make_icon.py` | Generates `app.ico` |
| `installer.iss` | Inno Setup installer definition |
| `scripts/setup_bin.ps1` | Downloads FFmpeg, aria2, and Deno into `bin` |
| `scripts/build.ps1` | Builds the app with PyInstaller and creates the installer |

## Download

Get the Windows installer from [GitHub Releases](https://github.com/FranciscoMBranca/youtube-downloader/releases/latest).

## Automated releases

The `.github/workflows/release.yml` workflow builds the app and installer when a `v*` tag is pushed.
To create a release from PowerShell:

```powershell
git tag v1.0.1
git push origin v1.0.1
```

You can also run the workflow from **Actions → Release → Run workflow**. Manual runs create a build
artifact by default; enable **publish** to create a GitHub Release.
