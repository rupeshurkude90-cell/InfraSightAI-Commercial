$ErrorActionPreference = "Stop"

# InfraSight Server initialisation.
# This version assumes the Server is currently launched by the signed-in Windows user.
# If a dedicated Windows service account is introduced later, its SID must be granted
# access to this directory and server.env before switching the service identity.

$DataDir = Join-Path $env:ProgramData "InfraSightAI-Commercial"
$EnvFile = Join-Path $DataDir "server.env"

# Create persistent directories.
@(
    $DataDir,
    (Join-Path $DataDir "logs"),
    (Join-Path $DataDir "backups")
) | ForEach-Object {
    New-Item -ItemType Directory -Force -Path $_ | Out-Null
}

# Preserve existing configuration. Create the base file only on first installation.
if (!(Test-Path -LiteralPath $EnvFile)) {
    @(
        "INFRASIGHT_BIND_HOST=127.0.0.1"
        "INFRASIGHT_PORT=8010"
        "INFRASIGHT_DATA_DIR=$DataDir"
        "INFRASIGHT_AGENT_TOKEN="
        "GEMINI_API_KEY="
        "GEMINI_MODEL=gemini-3.8-flash"
    ) | Set-Content -LiteralPath $EnvFile -Encoding ASCII
    Write-Host "Initial server configuration created."
}
else {
    Write-Host "Existing server configuration preserved."
}

# Generate a cryptographically random administrator token only when one is absent.
$Lines = @(Get-Content -LiteralPath $EnvFile)
$AdminLine = $Lines | Where-Object { $_ -match '^INFRASIGHT_ADMIN_TOKEN=' } | Select-Object -First 1
$AdminToken = ""
if ($AdminLine) {
    $AdminToken = $AdminLine.Substring("INFRASIGHT_ADMIN_TOKEN=".Length).Trim()
}

if ([string]::IsNullOrWhiteSpace($AdminToken)) {
    $Bytes = New-Object byte[] 32
    $Rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $Rng.GetBytes($Bytes) } finally { $Rng.Dispose() }
    $AdminToken = [Convert]::ToBase64String($Bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')

    $Lines = @($Lines | Where-Object { $_ -notmatch '^INFRASIGHT_ADMIN_TOKEN=' })
    $Lines += "INFRASIGHT_ADMIN_TOKEN=$AdminToken"
    Set-Content -LiteralPath $EnvFile -Value $Lines -Encoding ASCII
    Write-Host "A new administrator token was generated and stored securely."
}
else {
    Write-Host "Existing administrator token preserved."
}

# Restrict the persistent directory to the current user, SYSTEM and local Administrators.
# Child directories and files inherit these permissions.
$CurrentSid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
$SystemSid = New-Object System.Security.Principal.SecurityIdentifier("S-1-5-18")
$AdministratorsSid = New-Object System.Security.Principal.SecurityIdentifier("S-1-5-32-544")

$DirectoryAcl = New-Object System.Security.AccessControl.DirectorySecurity
$DirectoryAcl.SetAccessRuleProtection($true, $false)
$Inheritance = [System.Security.AccessControl.InheritanceFlags]::ContainerInherit -bor [System.Security.AccessControl.InheritanceFlags]::ObjectInherit
$Propagation = [System.Security.AccessControl.PropagationFlags]::None
$Allow = [System.Security.AccessControl.AccessControlType]::Allow

foreach ($Sid in @($CurrentSid, $SystemSid, $AdministratorsSid)) {
    $Rule = New-Object System.Security.AccessControl.FileSystemAccessRule($Sid, [System.Security.AccessControl.FileSystemRights]::FullControl, $Inheritance, $Propagation, $Allow)
    $DirectoryAcl.AddAccessRule($Rule)
}
Set-Acl -LiteralPath $DataDir -AclObject $DirectoryAcl

# Apply explicit restrictive ACL to the secrets file as well.
$FileAcl = New-Object System.Security.AccessControl.FileSecurity
$FileAcl.SetAccessRuleProtection($true, $false)
foreach ($Sid in @($CurrentSid, $SystemSid, $AdministratorsSid)) {
    $Rule = New-Object System.Security.AccessControl.FileSystemAccessRule($Sid, [System.Security.AccessControl.FileSystemRights]::FullControl, $Allow)
    $FileAcl.AddAccessRule($Rule)
}
Set-Acl -LiteralPath $EnvFile -AclObject $FileAcl

Write-Host "InfraSight persistent storage initialized."
Write-Host "Configuration ACL restricted to current user, SYSTEM and local Administrators."
Write-Host "Administrator token is not displayed. Do not share server.env or its contents."
Write-Host "Server must remain loopback-only until dashboard authentication and HTTPS are implemented."
