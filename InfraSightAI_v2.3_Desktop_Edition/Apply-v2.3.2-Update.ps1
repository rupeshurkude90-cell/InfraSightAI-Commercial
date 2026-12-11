param([string]$InstallPath = 'C:\InfraSightAI')
$ErrorActionPreference = 'Stop'
$Source = Join-Path $PSScriptRoot 'InfraSightAI_v2.3_Desktop_Edition'
if (-not (Test-Path (Join-Path $Source 'app\main.py'))) { throw "Package source not found: $Source. Extract the complete ZIP before running this script." }
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Open PowerShell using Run as administrator, then run this update script again.'
}
if (-not (Test-Path $InstallPath)) { throw "Existing InfraSight installation not found: $InstallPath" }
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backup = "C:\InfraSightAI_Backup\v2.3.2-preupdate-$stamp"
New-Item -ItemType Directory -Force -Path $backup | Out-Null
Write-Host "Backing up application files to $backup" -ForegroundColor Cyan
foreach ($folder in @('app','agent','service','desktop','installer','tests')) {
    $old = Join-Path $InstallPath $folder
    if (Test-Path $old) { Copy-Item $old (Join-Path $backup $folder) -Recurse -Force }
}
foreach ($file in @('requirements.txt','README.md','.gitignore')) {
    $old = Join-Path $InstallPath $file
    if (Test-Path $old) { Copy-Item $old (Join-Path $backup $file) -Force }
}
Write-Host 'Stopping InfraSight background task...' -ForegroundColor Cyan
Stop-ScheduledTask -TaskName 'InfraSightAI-BackgroundEngine' -ErrorAction SilentlyContinue
# Stop only InfraSight-owned engine processes; do not touch unrelated Python processes.
$owned = Get-CimInstance Win32_Process | Where-Object {
    $_.CommandLine -and $_.CommandLine.Contains($InstallPath) -and
    ($_.CommandLine -match 'engine_host\.py|uvicorn app\.main:app')
}
foreach ($proc in $owned) { Stop-Process -Id $proc.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 2
foreach ($folder in @('app','agent','service','desktop','installer','tests')) {
    $destination = Join-Path $InstallPath $folder
    if (Test-Path $destination) { Remove-Item $destination -Recurse -Force }
    Copy-Item (Join-Path $Source $folder) $destination -Recurse -Force
}
foreach ($file in @('requirements.txt','README.md','.gitignore')) {
    Copy-Item (Join-Path $Source $file) (Join-Path $InstallPath $file) -Force
}
# Persistent user data is intentionally not touched: .env, .venv and ProgramData remain.
Write-Host 'Updated application source. Re-registering engine task and desktop shortcut...' -ForegroundColor Cyan
& (Join-Path $InstallPath 'installer\Install-InfraSight.ps1') -LegacyProjectPath $InstallPath
if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { throw 'InfraSight installer returned a non-zero exit code.' }
Write-Host ''
Write-Host 'InfraSight AI v2.3.2 update completed.' -ForegroundColor Green
Write-Host "Application backup: $backup" -ForegroundColor Green
Write-Host 'Preserved: .env, .venv, C:\ProgramData\InfraSightAI and its database.' -ForegroundColor Green
