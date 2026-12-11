$ErrorActionPreference = "Stop"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Build = Join-Path $Here "build-agent"
$Dist = Join-Path $Here "dist-agent"
$Venv = Join-Path $Build ".venv"
New-Item -ItemType Directory -Force $Build | Out-Null
if (!(Test-Path $Venv)) { python -m venv $Venv }
$Py = Join-Path $Venv "Scripts\python.exe"
& $Py -m pip install --upgrade pip
& $Py -m pip install -r (Join-Path $Here "requirements-agent.txt") pyinstaller
$Project = Join-Path $Here "..\InfraSightAI_v2.3_Desktop_Edition"
& $Py -m PyInstaller --noconfirm --clean --onefile --name InfraSightAgent `
  --distpath $Dist --workpath (Join-Path $Build "work") --specpath $Build `
  --paths $Project --collect-all psutil `
  (Join-Path $Here "agent_entry.py")
Write-Host "Build output: $Dist\InfraSightAgent.exe"
Write-Warning "Packaging output is unvalidated. Test on a clean Windows VM before customer distribution."
