#define AppVersion "1.2.0-preview"
[Setup]
AppId={{741383A2-1EAB-494A-885C-8B7FBD44018F}
AppName=Eden Deck
AppVersion={#AppVersion}
AppPublisher=Alexandre Bialowas
DefaultDirName={localappdata}\Programs\EdenDeck
DefaultGroupName=Eden Deck
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19041
OutputDir=..\..\dist\windows
OutputBaseFilename=EdenDeck-Windows-Setup-1.2.0-preview
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\EdenDeck.exe
CloseApplications=yes
[Files]
Source: "..\..\dist\windows\app\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\Eden Deck"; Filename: "{app}\EdenDeck.exe"
Name: "{group}\Desinstalar Eden Deck"; Filename: "{uninstallexe}"
[Run]
Filename: "{app}\EdenDeck.exe"; Description: "Abrir Eden Deck e configurar Stream Deck"; Flags: nowait postinstall skipifsilent
[UninstallRun]
; Integration profiles/settings are intentionally retained. See Windows/README.md.
