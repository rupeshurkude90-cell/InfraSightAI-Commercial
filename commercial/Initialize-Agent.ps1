$ErrorActionPreference = "Stop"

$DataDir = Join-Path $env:ProgramData "InfraSightAI-Commercial\Agent"
$EnvFile = Join-Path $DataDir "agent.env"
$ServerEnv = Join-Path $env:ProgramData "InfraSightAI-Commercial\server.env"

New-Item -ItemType Directory -Force -Path $DataDir | Out-Null

# Preserve existing agent configuration
if (Test-Path $EnvFile) {
    Write-Host "Existing Agent configuration preserved."
    exit 0
}

$Token = ""

# Reuse the local server token when installed on the same PC
if (Test-Path $ServerEnv) {
    $TokenLine = Get-Content $ServerEnv |
        Where-Object { $_ -match '^INFRASIGHT_AGENT_TOKEN=' } |
        Select-Object -First 1

    if ($TokenLine) {
        $Token = $TokenLine.Substring(
            "INFRASIGHT_AGENT_TOKEN=".Length
        )
    }
}

if ([string]::IsNullOrWhiteSpace($Token)) {
    Write-Host "Server token not found."
    Write-Host "Agent configuration must be completed before startup."
    exit 0
}

@(
    "INFRASIGHT_SERVER_URL=http://127.0.0.1:8010",
    "INFRASIGHT_AGENT_TOKEN=$Token",
    "INFRASIGHT_INTERVAL_SECONDS=30"
) | Set-Content $EnvFile -Encoding ASCII

Write-Host "Agent configuration initialized."