# InfraSight AI Commercial Edition — Build & 3CIT rollout plan

## Phase 0 — protect current baseline
1. Keep current v2.5 running unchanged.
2. Extract this ZIP to a new folder such as `C:\InfraSightAI-Commercial`.
3. Do not merge this folder into the current installation.

## Phase 1 — local packaging proof
1. Install Python 3.12 x64 on a Windows build machine.
2. Run `commercial\build-server.ps1`.
3. Run `commercial\build-agent.ps1`.
4. Verify outputs and dependencies on a clean Windows VM.
5. Compile Inno Setup templates after validating output paths.
6. Test local-only server and local agent on one machine.

Acceptance: server starts, `/api/health` returns 200, agent posts to local server, device metrics update, uninstall leaves database backup intact.

## Phase 2 — secure multi-PC architecture (required before 3CIT LAN demo)
- Dashboard login, session security and RBAC.
- HTTPS endpoint and certificate trust.
- Per-agent enrollment, unique credential issuance, revocation and rotation.
- Secure secret storage.
- Firewall allow-listing and audit logs.
- Windows service lifecycle and clean installer upgrade/uninstall.
- Remote agent connectivity tests.

Acceptance: a second PC can securely enroll and send telemetry to the server; revoked agents are rejected; unauthenticated dashboard/API access is denied.

## Phase 3 — GitHub distribution
1. Create a new repository `InfraSightAI-Commercial`.
2. Keep it private during development.
3. Push source without `.env`, databases, keys, tokens or customer data.
4. Build on GitHub Actions Windows runner.
5. Run automated tests and clean-machine install tests.
6. Sign EXE/MSI/installer using an organisation code-signing certificate.
7. Publish tagged GitHub Release with Server Setup, Agent Setup, SHA256 checksums and installation guide.
8. Share only release links with authorised 3CIT evaluators.

## 3CIT pilot layout
- One dedicated Windows Server/PC hosts the central service.
- Agent installs on authorised Windows PCs/servers.
- Printers/network appliances/TVs use agentless discovery or supported protocol adapters.
- Android/iOS require MDM/companion-app strategy; not this Windows agent.
- Gemini is optional and requires approval for outbound data processing.

## Questions to close with 3CIT
- Which Windows Server versions are supported?
- Which VLANs/subnets are in pilot scope?
- Is inbound HTTPS from client VLANs to server permitted?
- Is an internal CA certificate available?
- Is Gemini API use approved, or must AI be disabled?
- Who owns endpoint deployment, firewall changes and agent token revocation?
