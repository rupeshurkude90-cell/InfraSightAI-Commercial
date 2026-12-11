$ErrorActionPreference = "Stop"

$DataDir = Join-Path $env:ProgramData "InfraSightAI-Commercial"
$EnvFile = Join-Path $DataDir "server.env"

# Create persistent directories.
@(
    $DataDir,
    "$DataDir\logs",
    "$DataDir\backups"
) | ForEach-Object {
    New-Item -ItemType Directory -Force -Path $_ | Out-Null
}

# Create configuration only on first installation.
if (!(Test-Path $EnvFile)) {

    $rng = New-Object System.Security.Cryptography.RNGCryptoServiceProvider
    $bytes = New-Object byte[] 32

    $rng.GetBytes($bytes)
    $rng.Dispose()

    $token = [BitConverter]::ToString($bytes).Replace("-", "")

    @(
        "INFRASIGHT_BIND_HOST=127.0.0.1"
        "INFRASIGHT_PORT=8010"
        "INFRASIGHT_DATA_DIR=$DataDir"
        "INFRASIGHT_AGENT_TOKEN=$token"
        "GEMINI_API_KEY="
        "GEMINI_MODEL=gemini-3.8-flash"
    ) | Set-Content $EnvFile -Encoding ASCII

    Write-Host "Initial configuration created."
}
else {
    Write-Host "Existing configuration preserved."
}

Write-Host "InfraSight persistent storage initialized."