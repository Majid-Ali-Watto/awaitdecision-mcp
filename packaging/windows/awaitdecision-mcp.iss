; Inno Setup script for AwaitDecision MCP-Setup-<version>.exe. Built by .github/workflows/desktop-packages.yml:
;   iscc /DAppVersion=0.2.0 packaging\windows\awaitdecision-mcp.iss
; Installs for the current user only (no administrator rights), from the PyInstaller folder dist\AwaitDecision MCP.
; Each user's data is in %LOCALAPPDATA%\AwaitDecision MCP and is kept on uninstall.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "AwaitDecision MCP"
#define AppExe "AwaitDecision MCP.exe"

[Setup]
AppId={{6E0F3C1B-5B7A-4E4E-9C2B-AD3C1D7E2F41}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppName}
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist
OutputBaseFilename=AwaitDecision-MCP-Setup-{#AppVersion}
SetupIconFile=..\..\desktop\icons\awaitdecision-mcp.ico
UninstallDisplayIcon={app}\{#AppExe}
LicenseFile=..\..\LICENSE
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=force

[Tasks]
Name: "startup"; Description: "Start the server when I sign in (tray icon, no window)"; GroupDescription: "Background:"
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\..\dist\{#AppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon
Name: "{userstartup}\{#AppName}"; Filename: "{app}\{#AppExe}"; Parameters: "--background"; Tasks: startup

[Run]
Filename: "{app}\{#AppExe}"; Description: "Start {#AppName} now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; The tray app runs the server: stop it so its files can be removed.
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM ""{#AppExe}"""; Flags: runhidden; RunOnceId: "StopApp"
