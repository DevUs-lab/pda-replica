; Inno Setup script for the LinkBridge Windows installer.
;
; Build with:
;   iscc /DMyAppVersion=0.2.1 /DMySourceDir=..\..\dist\windows packaging\windows\linkbridge.iss
;
; The build-windows.ps1 script passes both defines automatically.

#ifndef MyAppVersion
  #define MyAppVersion "0.2.1"
#endif

#ifndef MySourceDir
  #define MySourceDir "..\..\dist\windows"
#endif

[Setup]
AppId={{4B7E2C1A-9D3F-4E6A-8B2C-7F1D5A9E3C6B}
AppName=LinkBridge
AppVersion={#MyAppVersion}
AppVerName=LinkBridge {#MyAppVersion}
AppPublisher=DevUsPK
AppPublisherURL=https://github.com/DevUs-lab/pda-replica
AppSupportURL=https://github.com/DevUs-lab/pda-replica/issues
AppUpdatesURL=https://github.com/DevUs-lab/pda-replica/releases
DefaultDirName={localappdata}\Programs\LinkBridge
DefaultGroupName=LinkBridge
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist
OutputBaseFilename=LinkBridge-{#MyAppVersion}-windows-setup
SetupIconFile=..\linkbridge.ico
UninstallDisplayIcon={app}\LinkBridge.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64
CloseApplications=yes
LicenseFile=..\..\LICENSE

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#MySourceDir}\LinkBridge.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#MySourceDir}\linkbridge-cli.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#MySourceDir}\platform-tools\*"; DestDir: "{app}\platform-tools"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#MySourceDir}\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#MySourceDir}\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#MySourceDir}\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\LinkBridge"; Filename: "{app}\LinkBridge.exe"
Name: "{group}\Uninstall LinkBridge"; Filename: "{uninstallexe}"
Name: "{autodesktop}\LinkBridge"; Filename: "{app}\LinkBridge.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\LinkBridge.exe"; Description: "{cm:LaunchProgram,LinkBridge}"; Flags: nowait postinstall skipifsilent
