; Conflict Guard installer (Inno Setup 6)
; Build the app first (scripts\build.bat), then compile this file:
;   "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" packaging\installer.iss
; Output: dist\installer\ConflictGuardSetup-1.1.0.exe
;
; Installs per user (no administrator rights needed), adds Start menu and
; optional desktop shortcuts, and registers a normal uninstaller in
; Settings > Apps. Your settings in %LOCALAPPDATA%\ConflictGuard are kept on
; uninstall; delete that folder yourself to remove them.

#define AppName "Conflict Guard"
#define AppVersion "1.1.0"

[Setup]
AppId={{6F2C1E5A-3B7D-4C8E-9A41-0C6000000001}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Conflict Guard contributors
AppPublisherURL=https://github.com/Maurice314/ConflictGuard
DefaultDirName={localappdata}\Programs\{#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist\installer
OutputBaseFilename=ConflictGuardSetup-{#AppVersion}
SetupIconFile=conflict_guard.ico
UninstallDisplayIcon={app}\Conflict Guard.exe
LicenseFile=..\LICENSE
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Add a desktop shortcut"

[Files]
Source: "..\dist\Conflict Guard\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{userprograms}\{#AppName}"; Filename: "{app}\Conflict Guard.exe"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\Conflict Guard.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Conflict Guard.exe"; Description: "Open Conflict Guard"; Flags: nowait postinstall skipifsilent
