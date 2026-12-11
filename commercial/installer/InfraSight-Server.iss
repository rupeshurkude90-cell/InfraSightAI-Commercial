#define AppName "InfraSight AI Server"
#define AppVersion "1.0.0"

[Setup]
AppId={{9E17D2C0-0C5A-4DA2-A3C7-3A1E1F210001}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=InfraSight AI

DefaultDirName={autopf}\InfraSightAI\Server
DefaultGroupName=InfraSight AI

OutputDir=output
OutputBaseFilename=InfraSight-Server-Setup

ArchitecturesInstallIn64BitMode=x64compatible

PrivilegesRequired=admin

Compression=lzma2
SolidCompression=yes

SetupLogging=yes
CloseApplications=yes
RestartApplications=no

UninstallDisplayIcon={app}\InfraSightServer.exe

[Dirs]
Name: "{commonappdata}\InfraSightAI-Commercial"
Name: "{commonappdata}\InfraSightAI-Commercial\logs"
Name: "{commonappdata}\InfraSightAI-Commercial\backups"

[Files]
Source: "..\dist-server\InfraSightServer\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

Source: "..\Start-InfraSightServer.ps1"; DestDir: "{app}"; Flags: ignoreversion

Source: "..\Initialize-Server.ps1"; DestDir: "{app}"; Flags: ignoreversion

[Icons]

; Dashboard
Name: "{group}\InfraSight AI Dashboard"; Filename: "{sys}\cmd.exe"; Parameters: "/c start http://127.0.0.1:8010"

; Server controls
Name: "{group}\Start InfraSight Server"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\Start-InfraSightServer.ps1"" -Action Start"

Name: "{group}\Stop InfraSight Server"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\Start-InfraSightServer.ps1"" -Action Stop"

Name: "{group}\Restart InfraSight Server"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\Start-InfraSightServer.ps1"" -Action Restart"

; Per-machine Windows login startup
Name: "{commonstartup}\InfraSight AI Server"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\Start-InfraSightServer.ps1"" -Action Start"

[Run]

; Initialize persistent configuration.
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\Initialize-Server.ps1"""; Flags: runhidden waituntilterminated

; Start server after installation.
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\Start-InfraSightServer.ps1"" -Action Start"; Flags: runhidden nowait

[UninstallRun]

; Stop server before removing application files.
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\Start-InfraSightServer.ps1"" -Action Stop"; Flags: runhidden waituntilterminated; RunOnceId: "StopInfraSightServer"

[UninstallDelete]

; Intentionally preserve ProgramData.
; Database, configuration, logs and backups are customer data.