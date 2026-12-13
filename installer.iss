#ifndef AppVersion
  #define AppVersion "1.0"
#endif

[Setup]
AppName=YT Downloader
AppVersion={#AppVersion}
AppPublisher=Francisco Brança
AppPublisherURL=https://github.com/FranciscoMBranca
DefaultDirName={autopf}\YT Downloader
DefaultGroupName=YT Downloader
PrivilegesRequired=lowest
OutputDir=installer
OutputBaseFilename=YT_Downloader_Setup
Compression=lzma2/fast
SolidCompression=no
WizardStyle=modern
SetupIconFile=app.ico
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\YT Downloader.exe
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "pt"; MessagesFile: "compiler:Languages\Portuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho no ambiente de trabalho"; GroupDescription: "Atalhos:"

[Files]
Source: "dist\YT Downloader\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\YT Downloader"; Filename: "{app}\YT Downloader.exe"
Name: "{autodesktop}\YT Downloader"; Filename: "{app}\YT Downloader.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\YT Downloader.exe"; Description: "Abrir o YT Downloader"; Flags: nowait postinstall skipifsilent
