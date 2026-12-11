# InfraSight AI v2.3.1 – Desktop Stability Update

## Purpose
This is a corrective update to the v2.3 Desktop Edition. It fixes the blocking desktop startup flow, improves engine diagnostics, prevents duplicate engine startup, and makes the installer explicitly select Python 3.12 or 3.11 rather than accidentally using a different default Python.

## Included
- Existing v2.2 application, dashboard, APIs, discovery, Gemini, alerts, notifications, reports and endpoint agent retained from the supplied v2.3 baseline.
- PySide6 launcher uses a background QThread for startup/health checks; the UI does not wait synchronously.
- Engine host writes stdout/stderr to `%PROGRAMDATA%\InfraSightAI\logs\engine-console.log` and application logs to `engine.log`.
- Duplicate engine startup is skipped when the local health endpoint already responds.
- Installer selects Python 3.12 first, then 3.11; it detects and moves an incompatible existing `.venv` aside before creating a supported one.
- Scheduled task is recreated with the current interactive user and single-instance policy.
- Existing ProgramData `.env` and database are not overwritten; a timestamped DB backup is created.

## Requirements
- Windows 10/11 x64
- Python 3.12 x64 recommended (3.11 x64 supported)
- PowerShell 5.1+
- Administrator PowerShell for scheduled-task registration

## Safe migration from v2.3
1. Stop the manually running Uvicorn process with Ctrl+C, if it is open.
2. Open PowerShell as Administrator.
3. Back up `C:\ProgramData\InfraSightAI` and `C:\InfraSightAI\.env`/`infrasight.db` if present.
4. Extract this package into `C:\InfraSightAI` and allow the updated files to replace the previous v2.3 files. Do not delete ProgramData.
5. Run:
   ```powershell
   Set-ExecutionPolicy -Scope Process Bypass
   .\installer\Install-InfraSight.ps1 -LegacyProjectPath 'C:\InfraSightAI'
   ```
6. Double-click the `InfraSight AI` desktop shortcut.
7. Verify `http://127.0.0.1:8000/api/health` returns status `ok`.

## Logs
- `%PROGRAMDATA%\InfraSightAI\logs\engine.log`
- `%PROGRAMDATA%\InfraSightAI\logs\engine-console.log`
- `%LOCALAPPDATA%\InfraSightAI\logs\launcher.log`

## Important limitations
This remains a source-based Windows setup using a logon scheduled task, not a signed prebuilt installer or a true Windows Service Control Manager service. Build and test the executable installer on Windows before distributing it. LAN/Internet exposure is not enabled; the API binds to loopback. Preserve your old project folder until the updated launcher, dashboard, agents, reports and Gemini functions have been validated.


## v2.3.2 desktop/discovery update

- Network discovery runs as a single background job; the dashboard polls job status rather than holding the HTTP request open.
- Windows ARP and ICMP helper processes use `CREATE_NO_WINDOW`; discovery concurrency is capped to reduce CPU/process spikes.
- The background engine loads `C:\ProgramData\InfraSightAI\config\.env` before setting defaults, creates a local agent token if none exists, and starts the controller PC's endpoint collector automatically after API readiness.
- Local endpoint telemetry is sent to `http://127.0.0.1:8000`; remote endpoint agents remain separately enrollable.
