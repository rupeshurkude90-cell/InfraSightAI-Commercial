$ErrorActionPreference='Stop'
Stop-ScheduledTask -TaskName 'InfraSightAI-BackgroundEngine' -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName 'InfraSightAI-BackgroundEngine' -Confirm:$false -ErrorAction SilentlyContinue
$Shortcut=Join-Path ([Environment]::GetFolderPath('Desktop')) 'InfraSight AI.lnk'
Remove-Item $Shortcut -Force -ErrorAction SilentlyContinue
Write-Host 'Launcher task and desktop shortcut removed. Data in ProgramData\InfraSightAI has been preserved.' -ForegroundColor Green
