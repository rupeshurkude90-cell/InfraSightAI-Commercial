#define AppName "InfraSight AI Agent"
#define AppVersion "1.0.0"

[Setup]
AppId={{9E17D2C0-0C5A-4DA2-A3C7-3A1E1F210002}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=InfraSight AI
DefaultDirName={autopf}\InfraSightAI\Agent
DefaultGroupName=InfraSight AI Agent
OutputDir=output
OutputBaseFilename=InfraSight-Agent-Setup
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
Compression=lzma2
SolidCompression=yes
SetupLogging=yes
CloseApplications=yes
RestartApplications=no
UninstallDisplayIcon={app}\InfraSightAgent.exe

[Dirs]
Name: "{commonappdata}\InfraSightAI-Commercial\Agent"

[Files]
Source: "..\dist-agent\InfraSightAgent.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\Start-InfraSightAgent.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\Initialize-Agent.ps1"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Start InfraSight Agent"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\Start-InfraSightAgent.ps1"" -Action Start"
Name: "{group}\Stop InfraSight Agent"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\Start-InfraSightAgent.ps1"" -Action Stop"
Name: "{commonstartup}\InfraSight AI Agent"; Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\Start-InfraSightAgent.ps1"" -Action Start"

[Run]
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\Initialize-Agent.ps1"""; Flags: runhidden waituntilterminated
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\Start-InfraSightAgent.ps1"" -Action Start"; Flags: runhidden nowait

[UninstallRun]
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\Start-InfraSightAgent.ps1"" -Action Stop"; Flags: runhidden waituntilterminated; RunOnceId: "StopInfraSightAgent"

[UninstallDelete]
; Preserve persistent Agent configuration in ProgramData.