# YT Downloader

App desktop (Windows) para baixar vídeos, áudio e playlists do YouTube em alta qualidade.

- Pré-visualização do vídeo/playlist (miniatura, duração, tamanho estimado, lista de vídeos com seleção)
- Download repartido (várias ligações por ficheiro, via `aria2c`)
- Vários downloads em simultâneo, com fila e progresso por ficheiro
- Vídeo até 8K, ou só áudio (MP3, M4A, OPUS, FLAC, WAV)
- Interface moderna em CustomTkinter
- Tudo incluído: `yt-dlp` (embutido), `ffmpeg` e `aria2c` (pasta `bin`)

Criado por [**Francisco Brança**](https://github.com/FranciscoMBranca)

## Executar a partir do código

```powershell
pip install -r requirements.txt
.\scripts\setup_bin.ps1      # obtém ffmpeg e aria2c para a pasta bin (via winget)
python yt_downloader.py
```

Para qualidades máximas no YouTube, o `yt-dlp` precisa de um runtime JavaScript no PC (Deno, Node.js ou Bun).

## Gerar o .exe e o instalador

```powershell
.\scripts\build.ps1
```

Resultado: `dist\YT Downloader\` (app portátil) e `installer\YT_Downloader_Setup.exe`
(requer o Inno Setup 6: `winget install JRSoftware.InnoSetup`).

Notas:
- O Windows não carrega algumas DLLs de caminhos muito longos. O `build.ps1` compila o instalador a
  partir de uma pasta temporária curta; execute o `.exe` a partir de um caminho curto.
- A pasta `bin` não vai para o Git (ficheiros grandes). Recrie-a com `scripts\setup_bin.ps1`.

## Estrutura

| Ficheiro | Função |
|---|---|
| `yt_downloader.py` | Aplicação completa |
| `make_icon.py` | Gera o `app.ico` |
| `installer.iss` | Script do instalador (Inno Setup) |
| `scripts/setup_bin.ps1` | Copia `ffmpeg.exe` e `aria2c.exe` para `bin` |
| `scripts/build.ps1` | PyInstaller + instalador |

## Download

Instalador para Windows: [Releases](https://github.com/FranciscoMBranca/youtube-downloader/releases/latest)
(ou direto: `https://github.com/FranciscoMBranca/youtube-downloader/releases/latest/download/YT_Downloader_Setup.exe`).

## Releases automáticas (GitHub Actions)

O workflow `.github/workflows/release.yml` compila o app, gera o instalador e publica a release:

```powershell
git tag v1.0.1
git push origin v1.0.1
```

Também pode correr manualmente em **Actions → Release → Run workflow** (por defeito só gera o instalador
como artefacto, sem publicar; marque «publish» para criar a release).
