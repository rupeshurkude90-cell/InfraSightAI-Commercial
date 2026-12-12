[CmdletBinding()]
param(
    [ValidateSet("Start", "Stop", "Restart")]
    [string]$Action = "Start"
)

$ErrorActionPreference = "Stop"

$AppDir = $PSScriptRoot
$Exe = Join-Path $AppDir "InfraSightAgent.exe"
$DataDir = Join-Path $env:ProgramData "InfraSightAI-Commercial\Agent"
$EnvFile = Join-Path $DataDir "agent.env"
$LogDir = Join-Path $DataDir "logs"

function Get-AgentProcess {
    Get-CimInstance Win32_Process -Filter "Name='InfraSightAgent.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.ExecutablePath -eq $Exe }
}

if ($Action -in @("Stop", "Restart")) {
    Get-AgentProcess | ForEach-Object {
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Seconds 2
}

if ($Action -in @("Start", "Restart")) {
    if (!(Test-Path $Exe)) {
        throw "Agent executable not found: $Exe"
    }
    if (!(Test-Path $EnvFile)) {
        throw "Agent configuration not found: $EnvFile. Run Initialize-Agent.ps1 first."
    }

    if (Get-AgentProcess) {
        Write-Host "InfraSight Agent is already running."
        exit 0
    }

    New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

    # The EXE reads this path and loads the settings itself. Secrets are not placed
    # in command-line arguments.
    $env:INFRASIGHT_AGENT_ENV = $EnvFile

    Start-Process -FilePath $Exe -WorkingDirectory $AppDir -WindowStyle Hidden

    Write-Host "InfraSight Agent startup requested."
    Write-Host "Log file: $(Join-Path $LogDir 'agent.log')"
}
