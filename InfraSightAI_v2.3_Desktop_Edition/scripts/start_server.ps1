Set-Location (Split-Path -Parent $PSScriptRoot)
if (!(Test-Path ".venv\\Scripts\\Activate.ps1")) { Write-Error "Virtual environment .venv not found. Create it and install requirements first."; exit 1 }
. .\.venv\Scripts\Activate.ps1
if (!(Test-Path ".env")) { Write-Error ".env not found. Copy .env.example to .env and configure GEMINI_API_KEY."; exit 1 }
if (!$env:INFRASIGHT_AGENT_TOKEN) { $env:INFRASIGHT_AGENT_TOKEN = Read-Host "Enter your existing InfraSight agent token" }
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
