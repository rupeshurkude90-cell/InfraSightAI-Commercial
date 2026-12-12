$ErrorActionPreference = "Stop"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Project = [System.IO.Path]::GetFullPath((Join-Path $Here "..\InfraSightAI_v2.3_Desktop_Edition"))
$Build = Join-Path $Here "build-server"
$Dist = Join-Path $Here "dist-server"
$Venv = Join-Path $Build ".venv"
$Entry = Join-Path $Here "server_entry.py"
$Requirements = Join-Path $Here "requirements-server.txt"

if (!(Test-Path $Project)) { throw "Application source folder not found: $Project" }
if (!(Test-Path $Entry)) { throw "Server entry point not found: $Entry" }
if (!(Test-Path $Requirements)) { throw "Requirements file not found: $Requirements" }
New-Item -ItemType Directory -Force -Path $Build | Out-Null
if (!(Test-Path $Venv)) {
    python -m venv $Venv
    if ($LASTEXITCODE -ne 0) { throw "Python virtual environment creation failed." }
}
$Py = Join-Path $Venv "Scripts\python.exe"
if (!(Test-Path $Py)) { throw "Build Python not found: $Py" }

Write-Host "Installing/updating Server build dependencies..."
& $Py -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed." }
& $Py -m pip install -r $Requirements pyinstaller
if ($LASTEXITCODE -ne 0) { throw "Server build dependency installation failed." }
& $Py -m py_compile $Entry
if ($LASTEXITCODE -ne 0) { throw "Server entry-point syntax check failed." }

$Running = Get-CimInstance Win32_Process -Filter "Name='InfraSightServer.exe'" -ErrorAction SilentlyContinue
if ($Running) { throw "InfraSightServer.exe is running. Stop the Server before rebuilding." }

Write-Host "Building InfraSightServer.exe..."
Push-Location $Project
try {
    & $Py -m PyInstaller --noconfirm --clean --onedir --console --name InfraSightServer `
        --distpath $Dist --workpath (Join-Path $Build "work") --specpath $Build `
        --paths $Project `
        --hidden-import app.main --hidden-import app.monitor `
        --hidden-import app.network_discovery --hidden-import app.device_enrichment `
        --hidden-import app.notifications --hidden-import ai_engine.troubleshooting `
        --hidden-import ai_engine.gemini_client --collect-all uvicorn `
        --collect-all fastapi --collect-all google.genai --collect-all dotenv `
        --add-data "$Project\app\dashboard.html;app" `
        $Entry
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE." }
}
finally { Pop-Location }

$Exe = Join-Path $Dist "InfraSightServer\InfraSightServer.exe"
if (!(Test-Path $Exe)) { throw "Build completed without expected executable: $Exe" }
Write-Host "SUCCESS: InfraSight Server build completed."
Write-Host "Executable: $Exe"
Write-Warning "Validate functionality and security before customer distribution."
