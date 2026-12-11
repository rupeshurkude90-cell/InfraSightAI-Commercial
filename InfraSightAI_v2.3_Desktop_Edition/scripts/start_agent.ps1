Set-Location (Split-Path -Parent $PSScriptRoot)
if (!(Test-Path ".venv\\Scripts\\Activate.ps1")) { Write-Error "Virtual environment .venv not found."; exit 1 }
. .\.venv\Scripts\Activate.ps1
if (!$env:INFRASIGHT_AGENT_TOKEN) { $env:INFRASIGHT_AGENT_TOKEN = Read-Host "Enter the same InfraSight agent token used by the server" }
if (!$env:INFRASIGHT_SERVER_URL) { $env:INFRASIGHT_SERVER_URL = "http://127.0.0.1:8000" }
python agent\endpoint_agent.py
