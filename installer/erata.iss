; Skrip Inno Setup untuk Erata. Dipanggil dari workflow dengan /DAppVersion=x.y.z
ifndef AppVersion
  define AppVersion "2.0.0"
endif

[Setup]
AppId={{B6D3F1E2-5A47-4C0B-9E1A-7C2D8F4A3E61}
AppName=Erata
AppVersion={AppVersion}
AppPublisher=MonashBlue
DefaultDirName={localappdata}\Programs\Erata
DefaultGroupName=Erata
PrivilegesRequired=lowest
OutputDir=..\installer-out
OutputBaseFilename=Erata-Setup-{AppVersion}
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=..\web\favicon.ico
UninstallDisplayIcon={app}\Erata.exe
DisableProgramGroupPage=yes
WizardStyle=modern

[Languages]
Name: "indonesian"; MessagesFile: "compiler:Languages\Indonesian.isl"

[Tasks]
Name: "desktopicon"; Description: "Buat pintasan di Desktop"; Flags: unchecked

[Files]
Source: "..\dist\Erata\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\Erata"; Filename: "{app}\Erata.exe"
Name: "{autodesktop}\Erata"; Filename: "{app}\Erata.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Erata.exe"; Description: "Jalankan Erata"; Flags: nowait postinstall skipifsilent
