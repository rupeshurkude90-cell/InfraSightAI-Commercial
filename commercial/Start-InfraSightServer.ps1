param(
    [ValidateSet("Start", "Stop", "Restart")]
    [string]$Action = "Start"
)

$ErrorActionPreference = "Stop"

$AppDir = $PSScriptRoot
$DataDir = Join-Path $env:ProgramData "InfraSightAI-Commercial"
$EnvFile = Join-Path $DataDir "server.env"
$LogDir = Join-Path $DataDir "logs"

# Support both the installed layout and the repository build output layout.
$ExeCandidates = @(
    (Join-Path $AppDir "InfraSightServer.exe"),
    (Join-Path $AppDir "dist-server\InfraSightServer\InfraSightServer.exe"),
    (Join-Path $AppDir "dist-server\InfraSightServer.exe")
)

$Exe = $ExeCandidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1

function Get-InfraSightProcess {
    if (-not $Exe) { return @() }

    $ExpectedPath = [System.IO.Path]::GetFullPath($Exe)
    Get-CimInstance Win32_Process -Filter "Name='InfraSightServer.exe'" |
        Where-Object {
            $_.ExecutablePath -and
            [System.IO.Path]::GetFullPath($_.ExecutablePath) -ieq $ExpectedPath
        }
}

if ($Action -eq "Stop" -or $Action -eq "Restart") {
    if ($Exe) {
        Get-InfraSightProcess | ForEach-Object {
            Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
        }
        Start-Sleep -Seconds 2
    }
}

if ($Action -eq "Start" -or $Action -eq "Restart") {
    if (-not $Exe) {
        Write-Host "Server executable was not found in the expected locations:"
        $ExeCandidates | ForEach-Object { Write-Host "  $_" }
        throw "Build the Server first, or place the executable in the commercial folder."
    }

    if (-not (Test-Path -LiteralPath $EnvFile -PathType Leaf)) {
        throw "Configuration not found: $EnvFile. Run Initialize-Server.ps1 first."
    }

    if (Get-InfraSightProcess) {
        Write-Host "InfraSight Server is already running."
        exit 0
    }

    New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

    # Keep the server local-only. The application also rejects unsafe non-loopback binds.
    $env:INFRASIGHT_ENV_FILE = $EnvFile
    $env:INFRASIGHT_DATA_DIR = $DataDir
    $env:INFRASIGHT_BIND_HOST = "127.0.0.1"
    $env:INFRASIGHT_PORT = "8010"

    $ExeDir = Split-Path -Parent $Exe
    Start-Process `
        -FilePath $Exe `
        -WorkingDirectory $ExeDir `
        -RedirectStandardOutput (Join-Path $LogDir "server-output.log") `
        -RedirectStandardError (Join-Path $LogDir "server-error.log")

    Write-Host "InfraSight AI Server startup requested."
    Write-Host "Executable: $Exe"
    Write-Host "Dashboard: http://127.0.0.1:8010"
    Write-Host "Logs: $LogDir"
}
