#define MyAppName "InfraSight AI"
#define MyAppVersion "2.3.0"
[Setup]
AppId={{A51A7B92-6E9D-4B55-9D0B-123456789230}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={autopf}\InfraSight AI
DefaultGroupName=InfraSight AI
OutputDir=output
OutputBaseFilename=InfraSightAI-Setup-v2.3.0
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=admin
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\launcher\InfraSightLauncher.exe

[Dirs]
Name: "{commonappdata}\InfraSightAI\config"
Name: "{commonappdata}\InfraSightAI\logs"
Name: "{commonappdata}\InfraSightAI\backups"

[Files]
Source: "..\dist\InfraSightEngine\*"; DestDir: "{app}\engine"; Flags: recursesubdirs ignoreversion
Source: "..\dist\InfraSightLauncher\*"; DestDir: "{app}\launcher"; Flags: recursesubdirs ignoreversion
Source: "..\.env.example"; DestDir: "{commonappdata}\InfraSightAI\config"; DestName: ".env.example"; Flags: onlyifdoesntexist

[Icons]
Name: "{autodesktop}\InfraSight AI"; Filename: "{app}\launcher\InfraSightLauncher.exe"
Name: "{group}\InfraSight AI"; Filename: "{app}\launcher\InfraSightLauncher.exe"

[Run]
Filename: "{sys}\schtasks.exe"; Parameters: "/Create /TN InfraSightAI-BackgroundEngine /SC ONLOGON /TR ""{app}\engine\InfraSightEngine.exe"" /F"; Flags: runhidden
Filename: "{sys}\schtasks.exe"; Parameters: "/Run /TN InfraSightAI-BackgroundEngine"; Flags: runhidden
Filename: "{app}\launcher\InfraSightLauncher.exe"; Description: "Launch InfraSight AI"; Flags: postinstall nowait

[UninstallRun]
Filename: "{sys}\schtasks.exe"; Parameters: "/End /TN InfraSightAI-BackgroundEngine"; Flags: runhidden
Filename: "{sys}\schtasks.exe"; Parameters: "/Delete /TN InfraSightAI-BackgroundEngine /F"; Flags: runhidden
