param([string]$LegacyProjectPath = 'C:\InfraSightAI')
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Data = Join-Path $env:ProgramData 'InfraSightAI'
$Config = Join-Path $Data 'config'
$Logs = Join-Path $Data 'logs'
$Backups = Join-Path $Data 'backups'
New-Item -ItemType Directory -Force -Path $Data,$Config,$Logs,$Backups | Out-Null

# Select a supported interpreter explicitly; never create the venv from an unrelated default Python.
$PythonLauncher = Get-Command py -ErrorAction SilentlyContinue
$PythonVersion = $null
if ($PythonLauncher) {
    & py -3.12 --version *> $null
    if ($LASTEXITCODE -eq 0) { $PythonVersion = '3.12' }
    if (-not $PythonVersion) { & py -3.11 --version *> $null; if ($LASTEXITCODE -eq 0) { $PythonVersion = '3.11' } }
}
if (-not $PythonVersion) { throw 'Supported Python 3.12 or 3.11 was not found. Install Python 3.12 x64, then rerun this installer.' }
$Venv = Join-Path $Root '.venv'
$VenvPython = Join-Path $Venv 'Scripts\python.exe'
$UseExisting = $false
if (Test-Path $VenvPython) {
    $ExistingVersion = & $VenvPython -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
    if ($ExistingVersion -eq $PythonVersion) { $UseExisting = $true }
    else {
        $OldVenv = "$Venv.pre-v231-$(Get-Date -Format yyyyMMddHHmmss)"
        Rename-Item -Path $Venv -NewName (Split-Path $OldVenv -Leaf)
        Write-Host "Moved incompatible virtual environment to $OldVenv" -ForegroundColor Yellow
    }
}
if (-not $UseExisting) { & py -$PythonVersion -m venv $Venv; if ($LASTEXITCODE -ne 0) { throw 'Failed to create the Python virtual environment.' } }
& $VenvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw 'pip upgrade failed.' }
& $VenvPython -m pip install -r (Join-Path $Root 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }

# Preserve configuration and database; never overwrite existing ProgramData copies.
$ConfigTarget = Join-Path $Config '.env'
if (-not (Test-Path $ConfigTarget)) {
    $Candidates = @((Join-Path $LegacyProjectPath '.env'), (Join-Path $Root '.env'))
    $Copied = $false
    foreach ($Candidate in $Candidates) { if ((Test-Path $Candidate) -and -not $Copied) { Copy-Item $Candidate $ConfigTarget; $Copied = $true } }
    if (-not $Copied) { Copy-Item (Join-Path $Root '.env.example') $ConfigTarget }
}
$DataDb = Join-Path $Data 'infrasight.db'
if (-not (Test-Path $DataDb)) {
    $Candidates = @((Join-Path $LegacyProjectPath 'infrasight.db'), (Join-Path $Root 'infrasight.db'))
    foreach ($Candidate in $Candidates) { if (Test-Path $Candidate) { Copy-Item $Candidate $DataDb; break } }
}

# Back up persistent data before changing the scheduled task.
$Stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
if (Test-Path $DataDb) { Copy-Item $DataDb (Join-Path $Backups "infrasight-before-v232-$Stamp.db") }

$TaskName = 'InfraSightAI-BackgroundEngine'
Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
$PythonW = Join-Path $Venv 'Scripts\pythonw.exe'
$Engine = Join-Path $Root 'service\engine_host.py'
$Action = New-ScheduledTaskAction -Execute $PythonW -Argument ('"' + $Engine + '"') -WorkingDirectory $Root
$Trigger = New-ScheduledTaskTrigger -AtLogOn
$Settings = New-ScheduledTaskSettingsSet -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
$Principal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Principal $Principal -Description 'InfraSight AI background monitoring engine' -Force | Out-Null
Start-ScheduledTask -TaskName $TaskName

# Desktop shortcut starts the responsive launcher; it can also start the engine on demand.
$Launcher = Join-Path $Root 'desktop\launcher.py'
$ShortcutPath = Join-Path ([Environment]::GetFolderPath('Desktop')) 'InfraSight AI.lnk'
$Wsh = New-Object -ComObject WScript.Shell
$Shortcut = $Wsh.CreateShortcut($ShortcutPath)
$Shortcut.TargetPath = $PythonW
$Shortcut.Arguments = '"' + $Launcher + '"'
$Shortcut.WorkingDirectory = $Root
$Shortcut.Description = 'Open InfraSight AI Desktop Control Centre'
$Shortcut.Save()
Write-Host 'InfraSight AI v2.3.2 setup completed.' -ForegroundColor Green
Write-Host 'Persistent data: C:\ProgramData\InfraSightAI' -ForegroundColor Cyan
Write-Host 'Desktop shortcut: InfraSight AI' -ForegroundColor Cyan
Write-Host 'Engine log: C:\ProgramData\InfraSightAI\logs\engine.log' -ForegroundColor Cyan
Write-Host 'Engine console log: C:\ProgramData\InfraSightAI\logs\engine-console.log' -ForegroundColor Cyan
