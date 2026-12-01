# Security Reviews

Security audit reports and vulnerability assessments.

## Contents

| Document | Purpose |
|----------|---------|
| [2026-11-coursework-maintenance.md](2026-11-coursework-maintenance.md) | Maintenance summary: dependency updates, application fixes, CI changes and final results |
| [2026-11-coursework-evidence.md](2026-11-coursework-evidence.md) | Detailed investigation, historical test checkpoints, remediation map, artifact links and checksums |
| [dependency-baseline-2026-11-30.json](dependency-baseline-2026-11-30.json) | Original scan provenance, all affected component records and advisory IDs, and npm audit baseline |
| [dependency-verification-2026-11-30.json](dependency-verification-2026-11-30.json) | Completed updated scan: all 111 records, source revision, checksums, advisory-data freshness, and explicit analyzer scope |
| [security-review-2025-12-03-comprehensive.md](security-review-2025-12-03-comprehensive.md) | Full security audit with OWASP Top 10 analysis |
| [security-review-2025-12-03-git-diff.md](security-review-2025-12-03-git-diff.md) | Targeted review of recent code changes |

## Review Coverage

Security reviews analyze:
- Authentication and authorization implementation
- Input validation and sanitization
- OWASP Top 10 vulnerabilities
- Dependency vulnerabilities
- Configuration security

## Related

- [Threat Model](../architecture/threat-model.md) - Architectural threat analysis
- [ADR-0038](../adrs/ADR-0038-authentication-implementation.md) - Authentication implementation
- [ADR-0039](../adrs/ADR-0039-phase5-security-observability.md) - Security and observability
- [ADR-0043](../adrs/ADR-0043-httponly-cookie-authentication.md) - HttpOnly cookie authentication
