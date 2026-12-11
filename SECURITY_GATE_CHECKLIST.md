# Security gate checklist — must be completed before LAN exposure

- [ ] Dashboard login enabled and tested.
- [ ] RBAC roles defined (administrator, operator, read-only).
- [ ] HTTPS enforced; certificate trust validated on clients.
- [ ] No unauthenticated sensitive API routes.
- [ ] Per-agent enrollment credentials, unique per agent.
- [ ] Token rotation/revocation tested.
- [ ] Secrets protected at rest (DPAPI/secret manager).
- [ ] Inbound firewall restricted to approved subnets/ports.
- [ ] Rate limits and request size limits.
- [ ] Audit logging for admin actions and enrollment.
- [ ] SQLite backup/restore tested; concurrency/load reviewed.
- [ ] Dependency versions pinned and SBOM generated.
- [ ] EXE signed and SHA256 checksums published.
- [ ] Clean-install, upgrade, rollback, uninstall and reboot tests passed.
- [ ] Security review completed and accepted by 3CIT.
