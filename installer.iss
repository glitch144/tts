; TTS Builder — one-click installer (Inno Setup 6)
; Build with:
;   "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer.iss
; after build_windows.ps1 has created build\TTSBuilder.

#define AppName "TTS Builder"
#define AppVersion "0.1.0"
#define AppPublisher "TTS Builder"
#define AppId "{{8F3B7C2E-5A41-4D0E-9C6B-7E2A1F4B9D30}"

[Setup]
AppId={#AppId}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\TTS Builder
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#SourcePath}\dist
OutputBaseFilename=TTSBuilder-Setup
SetupIconFile={#SourcePath}\assets\icon.ico
UninstallDisplayIcon={app}\assets\icon.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; The bundle is large (model weights); allow a big setup.
DiskSpanning=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "{#SourcePath}\build\TTSBuilder\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\desktop.py"""; WorkingDir: "{app}"; IconFilename: "{app}\assets\icon.ico"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\desktop.py"""; WorkingDir: "{app}"; IconFilename: "{app}\assets\icon.ico"

[Run]
Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\desktop.py"""; WorkingDir: "{app}"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent
