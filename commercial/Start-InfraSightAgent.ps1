param(
    [ValidateSet("Start", "Stop", "Restart")]
    [string]$Action = "Start"
)

$ErrorActionPreference = "Stop"

$AppDir = $PSScriptRoot
$Exe = Join-Path $AppDir "InfraSightAgent.exe"
$DataDir = Join-Path $env:ProgramData "InfraSightAI-Commercial\Agent"
$EnvFile = Join-Path $DataDir "agent.env"

function Get-AgentProcess {
    Get-CimInstance Win32_Process -Filter "Name='InfraSightAgent.exe'" |
        Where-Object { $_.ExecutablePath -eq $Exe }
}

if ($Action -eq "Stop" -or $Action -eq "Restart") {
    Get-AgentProcess | ForEach-Object {
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Seconds 2
}

if ($Action -eq "Start" -or $Action -eq "Restart") {

    if (!(Test-Path $Exe)) {
        throw "Agent executable not found: $Exe"
    }

    if (!(Test-Path $EnvFile)) {
        throw "Agent configuration not found: $EnvFile"
    }

    if (Get-AgentProcess) {
        Write-Host "InfraSight Agent is already running."
        exit 0
    }

    $env:INFRASIGHT_AGENT_ENV = $EnvFile

    Start-Process -FilePath $Exe -WorkingDirectory $AppDir

    Write-Host "InfraSight Agent startup requested."
}