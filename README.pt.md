# YT Downloader

[English](README.md) | [Português](README.pt.md)

[![Última versão](https://img.shields.io/github/v/release/FranciscoMBranca/youtube-downloader?label=release&color=ef4444)](https://github.com/FranciscoMBranca/youtube-downloader/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/FranciscoMBranca/youtube-downloader/total?color=22c55e)](https://github.com/FranciscoMBranca/youtube-downloader/releases)
[![Build](https://img.shields.io/github/actions/workflow/status/FranciscoMBranca/youtube-downloader/release.yml?label=build)](https://github.com/FranciscoMBranca/youtube-downloader/actions)

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![CustomTkinter](https://img.shields.io/badge/CustomTkinter-interface%20desktop-1f6feb)
![yt-dlp](https://img.shields.io/badge/yt--dlp-motor%20de%20download-ff0000)
![Pillow](https://img.shields.io/badge/Pillow-processamento%20de%20imagem-70b7e5)
![FFmpeg](https://img.shields.io/badge/FFmpeg-processamento%20multim%C3%A9dia-007808?logo=ffmpeg&logoColor=white)
![aria2](https://img.shields.io/badge/aria2-transfer%C3%AAncia%20segmentada-b31b1b)
![Deno](https://img.shields.io/badge/Deno-runtime%20JavaScript-000000?logo=deno&logoColor=white)
![PyInstaller](https://img.shields.io/badge/PyInstaller-empacotamento-3572A5)
![Inno Setup](https://img.shields.io/badge/Inno%20Setup-instalador-264b77)
![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-workflow%20de%20release-2088FF?logo=githubactions&logoColor=white)
![Windows x64](https://img.shields.io/badge/Windows-x64-0078D6?logo=windows&logoColor=white)

Aplicação de ambiente de trabalho para Windows que permite descarregar vídeos, áudio e playlists do YouTube.

- Pré-visualização dos vídeos e playlists, com miniaturas, duração e tamanho estimado
- Seleção individual dos vídeos de uma playlist
- Vários downloads em simultâneo, com progresso por ficheiro
- Retoma dos downloads por terminar após reabrir a aplicação
- Nova tentativa de downloads com falha e consulta dos detalhes do erro
- Evita duplicados na fila; permite ignorar vídeos já descarregados
- Usa primeiro o downloader normal em ficheiros estimados abaixo de 16 MiB; reserva o aria2 para ficheiros maiores ou sem estimativa
- Reutiliza os dados recentes da pré-visualização para evitar uma nova análise ao iniciar o download
- Vídeo na melhor qualidade disponível ou extração de áudio em MP3, M4A, OPUS, FLAC ou WAV
- Desenvolvida com CustomTkinter; inclui yt-dlp, FFmpeg, aria2 e Deno na pasta `bin`

Criada por [**Francisco Brança**](https://github.com/FranciscoMBranca).

## Executar a partir do código-fonte

```powershell
pip install -r requirements.txt
.\scripts\setup_bin.ps1      # descarrega FFmpeg, aria2 e Deno para bin (via winget)
python yt_downloader.py
```

O runtime Deno incluído permite ao yt-dlp usar JavaScript para obter formatos de maior qualidade do YouTube.

## Criar o executável e o instalador

```powershell
.\scripts\build.ps1
```

O processo cria uma aplicação portátil em `dist\YT Downloader\` e um instalador em
`installer\YT_Downloader_Setup.exe`. É necessário o Inno Setup 6:
`winget install JRSoftware.InnoSetup`.

Notas:
- O Windows tem limitações com DLLs em caminhos muito longos. O script de compilação cria o instalador
  a partir de um caminho temporário curto; se houver problemas ao iniciar, instale ou execute a aplicação
  num caminho curto.
- A pasta `bin` não está no Git porque contém executáveis grandes. Pode recriá-la com
  `scripts\setup_bin.ps1`.

## Ficheiros do projeto

| Ficheiro | Função |
|---|---|
| `README.md` | Versão em inglês |
| `yt_downloader.py` | Aplicação de ambiente de trabalho |
| `make_icon.py` | Gera o ficheiro `app.ico` |
| `installer.iss` | Definição do instalador Inno Setup |
| `scripts/setup_bin.ps1` | Descarrega FFmpeg, aria2 e Deno para `bin` |
| `scripts/build.ps1` | Compila a aplicação com PyInstaller e cria o instalador |

## Download

Obtenha o instalador para Windows nas [releases do GitHub](https://github.com/FranciscoMBranca/youtube-downloader/releases/latest).

## Releases automáticas

O workflow `.github/workflows/release.yml` compila a aplicação e o instalador quando é enviada uma tag
`v*`. Para criar uma release no PowerShell:

```powershell
git tag v1.0.1
git push origin v1.0.1
```

Também pode executar o workflow em **Actions → Release → Run workflow**. As execuções manuais geram,
por predefinição, um artefacto de compilação; ative **publish** para criar uma release no GitHub.
