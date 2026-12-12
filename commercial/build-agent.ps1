$ErrorActionPreference = "Stop"

$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Build = Join-Path $Here "build-agent"
$Dist = Join-Path $Here "dist-agent"
$Venv = Join-Path $Build ".venv"
$Project = Join-Path $Here "..\InfraSightAI_v2.3_Desktop_Edition"
$Entry = Join-Path $Here "agent_entry.py"
$Requirements = Join-Path $Here "requirements-agent.txt"

if (!(Test-Path $Entry)) { throw "Agent entry point not found: $Entry" }
if (!(Test-Path $Requirements)) { throw "Agent requirements file not found: $Requirements" }
if (!(Test-Path (Join-Path $Project "agent\endpoint_agent.py"))) {
    throw "Endpoint Agent source not found under: $Project"
}

New-Item -ItemType Directory -Force -Path $Build | Out-Null
New-Item -ItemType Directory -Force -Path $Dist | Out-Null

if (!(Test-Path $Venv)) {
    python -m venv $Venv
}

$Py = Join-Path $Venv "Scripts\python.exe"
if (!(Test-Path $Py)) { throw "Build Python environment was not created: $Py" }

& $Py -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed." }

& $Py -m pip install -r $Requirements pyinstaller
if ($LASTEXITCODE -ne 0) { throw "Agent dependencies installation failed." }

# Remove only previous build outputs. Keep the virtual environment and source.
$OldSpec = Join-Path $Build "InfraSightAgent.spec"
if (Test-Path $OldSpec) { Remove-Item $OldSpec -Force }

& $Py -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --name InfraSightAgent `
    --distpath $Dist `
    --workpath (Join-Path $Build "work") `
    --specpath $Build `
    --paths $Project `
    --collect-all psutil `
    --collect-all requests `
    --hidden-import agent.endpoint_agent `
    --hidden-import psutil._psutil_windows `
    $Entry

if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

$Output = Join-Path $Dist "InfraSightAgent.exe"
if (!(Test-Path $Output)) { throw "Expected Agent EXE was not created: $Output" }

Write-Host "Agent build completed: $Output"
Write-Warning "Build success is not a security or integration certification. Test enrollment, telemetry, restart, revocation and clean-machine installation before release."
