# Architecture Documentation

Feature design briefs and architectural planning documents.

## Implementation guides

- [Application architecture](application.md) covers the layers, configuration, wiring tests, and source map.
- [Domain services](domain-services.md) pairs each aggregate with its persistence flow and test cases.
- [REST API and React UI](api-and-ui.md) covers the endpoints and the screens that call them.
- [Security and observability](security-and-observability.md) follows requests through authentication, logging, and rate limiting.

## Design briefs

| Document | Purpose |
|----------|---------|
| [2025-11-19-task-entity-and-service.md](2025-11-19-task-entity-and-service.md) | Task entity/service design plan with Definition of Done |
| [2025-11-24-appointment-entity-and-service.md](2025-11-24-appointment-entity-and-service.md) | Appointment entity/service implementation record |
| [threat-model.md](threat-model.md) | End-to-end threat model (assets, trust zones, mitigations) |

## Related

- [ADR Index](../adrs/README.md) - Architecture Decision Records
- [Design Notes](../design-notes/README.md) - Informal implementation notes
- [Requirements](../REQUIREMENTS.md) - Master requirements document
