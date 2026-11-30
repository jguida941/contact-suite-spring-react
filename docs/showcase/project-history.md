# Project history and milestones

Contact Suite grew out of the CS320 contact service. This page records the milestones, the original assignment, and the build results reported at the time. [Current build reports](../ci-cd/quality-reports.md) · [Future roadmap](../roadmaps/FUTURE_ROADMAP.md).

## Executive Summary

- **Overview**: Full-stack contact, task, appointment, and project tracker built with Spring Boot 4.0.0 and React 19.
- **Architecture highlights**: PostgreSQL + JPA with 17 Flyway migrations (V1-V17), JWT authentication with RBAC (issuer/audience claims, clock skew tolerance, token fingerprinting per ADR-0052), per-user data isolation, token-bucket rate limiting, structured logging with PII masking, Prometheus metrics, Docker packaging, Kubernetes-ready health probes, and 6 GitHub Actions workflows (CI/CD with OWASP Dependency-Check, CodeQL, ZAP DAST, API fuzzing, Claude Code, Claude Code Review).
- **My role**: Designed the schema (17 migrations), built 4 domain aggregates with services and controllers, wired the JWT security and observability stack, created a React 19 SPA using TanStack Query, packaged everything with Docker + Compose, and automated the stack via a Makefile (55 targets) and CI/CD pipelines.
- **Quality bar**: 1107 test executions on the recorded Linux matrix run, 90% line coverage (JaCoCo), 84% mutation score (PITest), and 7 CI quality gates (JaCoCo, PITest, SpotBugs, Checkstyle, OWASP Dependency-Check, Schemathesis API fuzzing, ZAP DAST).
  - Linux CI runs the full suite with Testcontainers/Postgres and enforces coverage/mutation gates; Windows CI uses the `skip-testcontainers` profile on H2 with a **reduced JaCoCo gate** that excludes container-only code paths while still running PITest. Legacy `getInstance()` suites are tagged `legacy-singleton` and can be run separately via `mvn test -Plegacy-singleton` without touching the main pipeline.

---

Started as the simple CS320 contact-service milestone and grew into a multi-entity suite (Contact, Task, Appointment, Project) with full persistence, Spring Boot 4.0.0, a React 19 SPA, and backward-compatible singletons. The work breaks down into:

1. Built the `Contact` and `ContactService` classes exactly as described in the original requirements.
2. Proved every rule with unit tests (length limits, null checks, unique IDs, add/update/delete behavior) using a shared `Validation` helper so exceptions surface clear messages.
3. Mirrored the same patterns for the `Task` entity/service (ID, name, description) and `Appointment` (ID, date, description) so all domains share validation, atomic updates, and singleton storage.
4. Persisted all aggregates through Spring Data JPA repositories and Flyway migrations (Postgres in dev/prod, Postgres via Testcontainers for SpringBootTests, H2 for targeted slices) while keeping the legacy `getInstance()` singletons alive for backward compatibility.
5. Added comprehensive security (JWT auth, per-user data isolation, rate limiting, CSRF protection) and observability (structured logging, Prometheus metrics, PII masking).
6. Built a production-ready React 19 SPA with TanStack Query, search/pagination/sorting, an admin dashboard, and full accessibility support.
7. Implemented Project/Task Tracker Evolution (ADR-0045 Phases 1–5): Project entity with CRUD operations and status tracking, task enhancements (status and due dates), task–project linking, appointment–task/project linking, and team collaboration via task assignment with access control.

Everything is packaged under `contactapp` with layered sub-packages (`domain`, `service`, `api`, `persistence`, `security`, `config`); production classes live in `src/main/java` and the JUnit tests in `src/test/java`. Spring Boot 4.0.0 provides the runtime with actuator health/info endpoints and Prometheus metrics.

## Phase Roadmap & Highlights

The phased plan in [`docs/REQUIREMENTS.md`](../REQUIREMENTS.md) governs scope. This snapshot keeps the status and headline deliverables handy while future phases (8+) stay visible.

| Phase | Status | Focus | Highlights |
|-------|--------|-------|------------|
| 0 | Complete | Domain guardrails | Defensive copies in Contact/Task services; appointment date-not-past fix |
| 1 | Complete | Spring Boot foundation | Services promoted to `@Service` beans; actuator health/info endpoints |
| 2 | Complete | REST API + DTOs | CRUD controllers at `/api/v1/**`; Bean Validation DTOs; OpenAPI-documented endpoints |
| 2.5 | Complete | OpenAPI fuzzing | Schemathesis workflows with spec validation/hardening |
| 3 | Complete | Persistence & storage | Spring Data JPA + Flyway; Postgres dev/prod; H2 slices + Testcontainers-backed SpringBootTests |
| 4 | Complete | React SPA | CRUD UI with TanStack Query + Vite/Tailwind stack; Vitest + Playwright suites |
| 5 | Complete | Security & observability | JWT auth, per-user tenancy, rate limiting, sanitized logging, Prometheus |
| 5.5 | Complete | CI security gates | ZAP DAST scans, password strength validation, CSP/Permissions-Policy headers |
| 6 | Complete | Packaging + CI | Makefile (55 targets), CI docker-build job, GHCR push, health checks |
| 7 | Complete | UX polish + Project Tracker (ADR-0045 Phases 1-5) | Search/pagination/sorting, toasts, empty states, admin dashboard; Project CRUD with status tracking, task status/due dates/project linking, appointment linking, task assignment with access control |

### Key Capabilities

- **Security & Observability** (Phase 5): JWT auth, per-user data isolation, rate limiting, CSRF protection, structured logging with correlation IDs, Prometheus metrics. See [Security Infrastructure](../architecture/security-and-observability.md#security-infrastructure) and [Observability Infrastructure](../architecture/security-and-observability.md#observability-infrastructure).
- **Project/Task Tracker** (ADR-0045 Phases 1-5): Project CRUD with status tracking, task status/due dates/assignment, task-project linking, appointment-task/project linking. See [Backend Domain & Services](../architecture/domain-services.md#backend-domain--services) and [ADR-0045](../adrs/ADR-0045-project-task-tracker-evolution.md) for details.

## Branches & History
- `master` (this branch) - the Spring Boot + React suite with persistence, CI, and the full UI.
- `original-cs320` - the unmodified CS320 milestone (HashMap-backed services + the original requirements/tests). Browse it at [`original-cs320`](https://github.com/jguida941/contact-suite-spring-react/tree/original-cs320) to compare the baseline against this modern implementation.

We tag releases from both branches so GitHub’s “Releases” view exposes the original assignment snapshot alongside the current platform.

## Backlog
- Full backlog lives in [`docs/logs/backlog.md`](../logs/backlog.md) and includes future ideas for reporting, observability, and domain enhancements.

## How to Use This Repository
If you're working through CS320 (or just exploring the project), the recommended flow is:
1. Read the requirements in `docs/cs320-requirements/contact-requirements/` so you understand the contact rules and service behavior.
2. Study `Contact.java`, `ContactService.java`, and `Validation.java`, then jump into the paired tests (`ContactTest.java` and `ContactServiceTest.java`) to see every rule exercised.
3. Run `mvn verify` and inspect the JUnit (Contact + service suites), JaCoCo, PITest, and dependency reports in `target/` to understand how the quality gates evaluate the project.
4. Experiment by breaking a rule on purpose, rerunning the build, and seeing which tests/gates fail, then fix the tests or code (and add/update assertions in both test classes) as needed.

## Resources & References
| Item                                                                               | Purpose                                                                  |
|------------------------------------------------------------------------------------|--------------------------------------------------------------------------|
| [docs/cs320-requirements/](../cs320-requirements/)                               | Original CS320 assignment requirements (contact, task, appointment).     |
| [docs/REQUIREMENTS.md](../REQUIREMENTS.md)                                       | Master document with scope, phases, checklist, and code examples.        |
| [docs/INDEX.md](../INDEX.md)                                                     | Full file/folder navigation for the repository.                          |
| [GitHub Actions workflows](../../.github/workflows)                                      | CI/CD definitions described above.                                       |
| [config/checkstyle](../../config/checkstyle)                                             | Checkstyle rules enforced in CI.                                         |
| [Java 17 (Temurin)](https://adoptium.net/temurin/releases/)                        | JDK used locally and in CI.                                              |
| [Apache Maven](https://maven.apache.org/)                                          | Build tool powering the project.                                         |
| [JUnit 5](https://junit.org/junit5/)                                               | Test framework leveraged in `ContactTest` and `ContactServiceTest`.      |
| [AssertJ](https://assertj.github.io/doc/)                                          | Fluent assertion library used across the test suites.                    |
| [PITest](https://pitest.org/)                                                      | Mutation testing engine enforced in CI.                                  |
| [OWASP Dependency-Check](https://jeremylong.github.io/DependencyCheck/)            | CVE scanning tool wired into Maven/CI.                                   |
| [Checkstyle](https://checkstyle.sourceforge.io/)                                   | Style/complexity checks.                                                 |
| [SpotBugs](https://spotbugs.github.io/)                                            | Bug pattern detector.                                                    |
| [CodeQL](https://codeql.github.com/docs/)                                          | Semantic security analysis.                                              |
