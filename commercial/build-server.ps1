$ErrorActionPreference = "Stop"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Project = Join-Path $Here "..\InfraSightAI_v2.3_Desktop_Edition"
$Build = Join-Path $Here "build-server"
$Dist = Join-Path $Here "dist-server"
$Venv = Join-Path $Build ".venv"
New-Item -ItemType Directory -Force $Build | Out-Null
if (!(Test-Path $Venv)) { python -m venv $Venv }
$Py = Join-Path $Venv "Scripts\python.exe"
& $Py -m pip install --upgrade pip
& $Py -m pip install -r (Join-Path $Here "requirements-server.txt") pyinstaller
Push-Location $Project
try {
  & $Py -m PyInstaller --noconfirm --clean --onedir --name InfraSightServer `
    --distpath $Dist --workpath (Join-Path $Build "work") --specpath $Build `
    --paths $Project --hidden-import app.main --hidden-import app.monitor `
    --hidden-import app.network_discovery --hidden-import app.device_enrichment `
    --hidden-import app.notifications --hidden-import ai_engine.troubleshooting `
    --hidden-import ai_engine.gemini_client --collect-all uvicorn `
    --collect-all fastapi --collect-all google.genai `
    --add-data "$Project\app\dashboard.html;app" `
    (Join-Path $Here "server_entry.py")
} finally { Pop-Location }
Write-Host "Build output: $Dist\InfraSightServer"
Write-Warning "Packaging output is unvalidated. Test on a clean Windows VM before customer distribution."
