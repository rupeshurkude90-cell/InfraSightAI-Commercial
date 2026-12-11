# InfraSight AI Commercial Edition — isolated starter workspace

This workspace is separate from the user's existing `C:\InfraSightAI` installation.
It carries forward the inspected v2.4/v2.5 source baseline and adds a first packaging scaffold.

## Product split
- Server: FastAPI application, SQLite, discovery, dashboard and AI integration.
- Agent: lightweight endpoint collector based on the existing `agent/endpoint_agent.py`.
- Distribution: GitHub Releases after Windows builds and validation.

## Important status
This is **not yet a production-ready commercial release** and does not contain signed, tested EXE installers.
The included PowerShell scripts are first-pass PyInstaller packaging scripts. The Inno Setup scripts are packaging templates. The agent currently authenticates with the existing shared X-Agent-Token and does not implement unique per-device enrolment, certificate pinning, token rotation or a setup wizard.
The application also lacks enterprise dashboard authentication/RBAC/SSO. The server host refuses a non-loopback bind unless a deliberate risk override is set; do not use that override on a corporate network.

## Preserve the working v2.5 installation
Do not copy this workspace over `C:\InfraSightAI`. Work only in this extracted folder.

## Build on Windows
Prerequisites on a dedicated Windows build PC:
1. Python 3.12 x64.
2. Inno Setup 6 (only for installer compilation).
3. Git (for repository/release workflow).
4. Windows Defender/SmartScreen and code-signing plan before customer distribution.

Run PowerShell in this folder:
```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\commercial\build-server.ps1
.\commercial\build-agent.ps1
```
Then compile the `.iss` files with Inno Setup after reviewing paths and lifecycle behavior.

## First local-only smoke test
- Keep `INFRASIGHT_BIND_HOST=127.0.0.1`.
- Configure the server's protected environment file and persistent data path.
- Start the server build and verify `/api/health`.
- On the same PC only, set agent `INFRASIGHT_SERVER_URL=http://127.0.0.1:8000` and a matching agent token, then run the agent.
- Confirm a managed endpoint appears and metrics update.

## Before multi-PC / 3CIT LAN use — mandatory engineering gates
1. Implement dashboard user authentication, RBAC and secure session handling.
2. Put the API behind HTTPS (reverse proxy or native TLS) and enforce firewall allow-lists.
3. Replace shared fleet token with one-time enrolment and unique per-agent credentials; support revocation and rotation.
4. Protect secrets with Windows DPAPI or a managed secret store; do not store plain-text shared tokens in customer-readable files.
5. Add installer lifecycle: Windows service or robust scheduled task, recovery, clean uninstall, upgrade/rollback, logs and data migration.
6. Add agent configuration wizard or secure enrollment command; no secrets compiled into binaries.
7. Test on clean Windows 10/11 and supported Windows Server versions, including reboot, upgrade, uninstall, AV/SmartScreen and offline behavior.
8. Security review, dependency pinning/SBOM, signed binaries and release checksum.
9. Validate remote agent network path and load with multiple agents.
10. Only then enable LAN binding; do not set `INFRASIGHT_ALLOW_UNHARDENED_LAN`.

## Platform coverage
- Windows endpoint agent: source exists; EXE packaging scaffold included, not yet clean-machine validated.
- Linux agent: Python source is broadly portable but needs a separate tested package/service profile.
- Android/iOS/TV/printers: agentless protocols or MDM/vendor integrations; not covered by this Windows agent.
