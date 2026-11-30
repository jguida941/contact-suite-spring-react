# Contact Suite

Manage contacts, projects, tasks, and appointments in a React app backed by Spring Boot. Assign tasks to teammates, track due dates, and link appointments to the work they belong to. A REST API enforces per-user access, and PostgreSQL stores the records.

[![Java CI](https://img.shields.io/github/actions/workflow/status/jguida941/contact-suite-spring-react/java-ci.yml?branch=master&label=Java%20CI&logo=github&logoColor=white)](https://github.com/jguida941/contact-suite-spring-react/actions/workflows/java-ci.yml)
[![CodeQL](https://img.shields.io/github/actions/workflow/status/jguida941/contact-suite-spring-react/codeql.yml?branch=master&label=CodeQL&logo=github&logoColor=white)](https://github.com/jguida941/contact-suite-spring-react/actions/workflows/codeql.yml)
[![Codecov](https://img.shields.io/codecov/c/github/jguida941/contact-suite-spring-react/master?label=Codecov&logo=codecov&logoColor=white)](https://codecov.io/gh/jguida941/contact-suite-spring-react)
[![JaCoCo](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/jguida941/contact-suite-spring-react/master/badges/jacoco.json)](docs/ci-cd/quality-reports.md#qa-summary)
[![PITest](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/jguida941/contact-suite-spring-react/master/badges/mutation.json)](docs/ci-cd/quality-reports.md#qa-summary)
[![SpotBugs](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/jguida941/contact-suite-spring-react/master/badges/spotbugs.json)](docs/ci-cd/quality-reports.md#static-analysis--quality-gates)
[![OWASP Dependency-Check](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/jguida941/contact-suite-spring-react/master/badges/dependency.json)](docs/ci-cd/quality-reports.md#static-analysis--quality-gates)
[![License](https://img.shields.io/badge/License-MIT-1D4ED8)](LICENSE)

## Run locally

From the repository root, use JDK 17, Maven 3.9+, Node.js 22 with npm, and Python 3.12 (the version used in CI).

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r scripts/requirements.txt
./scripts/run dev
```

Open the [React app](http://localhost:5173) or explore the endpoints in [Swagger UI](http://localhost:8080/swagger-ui.html). The default development database is in-memory H2. To keep data between runs, start Docker and use `./scripts/run dev --db postgres`. [Setup, CLI commands, and test profiles](docs/operations/local-development.md).

## Quality reports

The Java CI workflow publishes test, coverage, and static analysis reports. The screenshots below are historical examples, not current validation results. Open the latest workflow run for current evidence, or the coverage chart to explore individual packages. The [November 2026 maintenance record](docs/security-reviews/2026-11-coursework-maintenance.md) explains the dependency updates and corrected metric definitions.

| QA console | GitHub Actions summary |
| :---: | :---: |
| [<img src="https://github.com/user-attachments/assets/d1fc1a3e-844d-4a7a-9e84-d78abcb248f3" width="390" alt="React QA console with test, coverage, and mutation results">](https://github.com/user-attachments/assets/d1fc1a3e-844d-4a7a-9e84-d78abcb248f3) | [<img src="https://github.com/user-attachments/assets/69495c27-8e44-4383-8a41-192543384526" width="390" alt="GitHub Actions summary table of QA metrics for one build">](https://github.com/user-attachments/assets/69495c27-8e44-4383-8a41-192543384526) |

| SpotBugs analysis | Codecov coverage by package |
| :---: | :---: |
| [<img src="https://github.com/user-attachments/assets/419bd8e1-9974-4db2-ad3a-0f83a9c014db" width="390" alt="SpotBugs static analysis report">](https://github.com/user-attachments/assets/419bd8e1-9974-4db2-ad3a-0f83a9c014db) | [<img src="https://codecov.io/gh/jguida941/contact-suite-spring-react/graphs/sunburst.svg" width="270" alt="Codecov sunburst showing test coverage by package and class">](https://app.codecov.io/gh/jguida941/contact-suite-spring-react) |

[Read the reports and run the quality checks](docs/ci-cd/quality-reports.md).

## Documentation

| I want to… | Read |
| --- | --- |
| Understand the architecture | [Application layers and source map](docs/architecture/application.md) · [Architecture decisions](docs/adrs/README.md) |
| Follow a record from validation to storage | [Contact, task, appointment, and project services](docs/architecture/domain-services.md) |
| Work on the API or frontend | [REST endpoints](docs/architecture/api-and-ui.md#endpoint-summary) · [React UI](docs/architecture/api-and-ui.md#react-ui-layer-phase-4) |
| Understand access and monitoring | [Authentication and request tracing](docs/architecture/security-and-observability.md) · [Actuator endpoints](docs/operations/ACTUATOR_ENDPOINTS.md) |
| Build, test, or deploy | [CI/CD pipeline](docs/ci-cd/pipeline.md) · [Docker setup](docs/operations/DOCKER_SETUP.md) |
| Review dependency and CI maintenance | [November 2026 security and CI review](docs/security-reviews/2026-11-coursework-maintenance.md) |
| Explore the original CS320 assignment | [Project history](docs/showcase/project-history.md) · [Original requirements](docs/cs320-requirements/README.md) |

[Documentation index](docs/INDEX.md) · [Demo guide](docs/showcase/DEMO.md) · [Roadmap](docs/roadmaps/ROADMAP.md) · [License](LICENSE)
