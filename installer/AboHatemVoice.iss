; Abo Hatem Voice - Windows installer (Inno Setup 6)
; Build:  ISCC.exe /DMyAppVersion=1.0.0 installer\AboHatemVoice.iss
; Needs installer\bin\uv.exe (the GitHub workflow downloads it).

#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif
#define MyAppName "Abo Hatem Voice"
#define MyAppPublisher "Abo Hatem TechZone"
#define MyAppURL "https://github.com/Abo7atem/AboHatemVoice"

[Setup]
AppId={{8C5E2B7A-4F1D-4B9E-9A3C-2D6F1E7B5A40}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
DefaultDirName={localappdata}\Programs\AboHatemVoice
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=AboHatemVoice-Setup-{#MyAppVersion}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\assets\icon.ico
UninstallDisplayName={#MyAppName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\*.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\requirements.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\VERSION"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.en.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\assets\*"; DestDir: "{app}\assets"; Flags: ignoreversion recursesubdirs
Source: "..\examples\*"; DestDir: "{app}\examples"; Flags: ignoreversion recursesubdirs
; presets: keep the user's own edits when updating
Source: "..\presets\*"; DestDir: "{app}\presets"; Flags: onlyifdoesntexist recursesubdirs
Source: "setup_env.bat"; DestDir: "{app}\installer"; Flags: ignoreversion
Source: "bin\uv.exe"; DestDir: "{app}\installer\bin"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\app.py"""; WorkingDir: "{app}"; IconFilename: "{app}\assets\icon.ico"
Name: "{autoprograms}\{#MyAppName} - Repair AI engine"; Filename: "{app}\installer\setup_env.bat"; WorkingDir: "{app}"; IconFilename: "{app}\assets\icon.ico"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\app.py"""; WorkingDir: "{app}"; IconFilename: "{app}\assets\icon.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\installer\setup_env.bat"; WorkingDir: "{app}"; StatusMsg: "Installing the AI engine (Python, PyTorch, AI models). This downloads about 3 GB and can take a while..."; Flags: waituntilterminated
Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: """{app}\app.py"""; WorkingDir: "{app}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\.venv"
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\.uvcache"
Type: filesandordirs; Name: "{app}\checkpoints"
Type: filesandordirs; Name: "{app}\__pycache__"
Type: files; Name: "{app}\settings.json"
Type: files; Name: "{app}\log.txt"
