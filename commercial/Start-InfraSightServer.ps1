param(
    [ValidateSet("Start", "Stop", "Restart")]
    [string]$Action = "Start"
)

$ErrorActionPreference = "Stop"

$AppDir = $PSScriptRoot
$Exe = Join-Path $AppDir "InfraSightServer.exe"

$DataDir = Join-Path $env:ProgramData "InfraSightAI-Commercial"
$EnvFile = Join-Path $DataDir "server.env"
$LogDir = Join-Path $DataDir "logs"

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

function Get-InfraSightProcess {
    Get-CimInstance Win32_Process -Filter "Name='InfraSightServer.exe'" |
        Where-Object {
            $_.ExecutablePath -eq $Exe
        }
}

if ($Action -eq "Stop" -or $Action -eq "Restart") {

    Get-InfraSightProcess | ForEach-Object {
        Stop-Process -Id $_.ProcessId -Force
    }

    Start-Sleep -Seconds 2
}

if ($Action -eq "Start" -or $Action -eq "Restart") {

    if (!(Test-Path $Exe)) {
        throw "Server executable not found: $Exe"
    }

    if (!(Test-Path $EnvFile)) {
        throw "Configuration not found: $EnvFile"
    }

    # Avoid starting another instance.
    if (Get-InfraSightProcess) {
        Write-Host "InfraSight Server is already running."
        exit 0
    }

    $env:INFRASIGHT_ENV_FILE = $EnvFile
    $env:INFRASIGHT_DATA_DIR = $DataDir
    $env:INFRASIGHT_BIND_HOST = "127.0.0.1"
    $env:INFRASIGHT_PORT = "8010"

    Start-Process `
        -FilePath $Exe `
        -WorkingDirectory $AppDir `
        -RedirectStandardOutput "$LogDir\server-output.log" `
        -RedirectStandardError "$LogDir\server-error.log"

    Write-Host "InfraSight AI Server startup requested."
    Write-Host "Dashboard: http://127.0.0.1:8010"
}