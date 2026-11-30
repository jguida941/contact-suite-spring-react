# Maintaining earlier coursework: November 2026 security and CI review

**Review date: 2026-11-30.** This maintenance pass updates the dependencies and quality reporting of an older coursework project. It records the evidence behind the changes, including work still awaiting a complete validation run. A successful dependency audit describes the packages and advisory database examined at that time; it is not a guarantee that the application has no security defects.

## Historical context

Contact Suite began as the [CS320 assignment](../showcase/project-history.md) in 2025. Maintenance continued in January 2026: the history records [Spring Boot](https://github.com/jguida941/contact-suite-spring-react/commit/3099f64024eafcadc78451bbe50e4fc5d54a343d), [Testcontainers](https://github.com/jguida941/contact-suite-spring-react/commit/fd13ebd34063e3ffc2b6681d2c45f985e4f19b98), and [React Router](https://github.com/jguida941/contact-suite-spring-react/commit/1dc71763a1c54fc3faadddf38b6a3690e0438ce3) updates on January 11. This November review revisits those dependencies and the CI behavior after additional upstream disclosures and releases.

There is no preserved, comparable clean scan establishing that the 2025 project had zero known vulnerabilities. Nor does the current report establish that every finding was first disclosed in 2026. The comparison below uses an actual November report from the older dependency set, with its revision, artifact identifiers, checksums, component records, and advisory IDs preserved in the [machine-readable baseline](dependency-baseline-2026-11-30.json).

## What the original numbers meant

The archived [Java CI run](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46498211604), at revision `961e099516b24435a4ed3332a2ea3fb3f155e42c`, produced this Dependency-Check 12.1.9 result:

| Measurement | Recorded value | Meaning |
| --- | ---: | --- |
| Dependency records scanned | 127 | Report entries, including embedded components |
| Affected dependency records | 17 | Entries with at least one advisory match |
| Advisory matches | 197 | Dependency/advisory pairs; an ID can match several components |
| Distinct advisory IDs | 145 | IDs counted once across the report |

Consequently, “197 vulnerabilities out of 127 scanned” mixed two different units. A library can have several advisories, and one advisory can appear against several libraries or bundled copies. The 197 matches comprised 30 critical, 61 high, 97 medium, and 9 low severity matches. These are scanner observations, not 197 demonstrated exploitation paths; distinct advisory IDs are also not necessarily distinct underlying flaws because identifiers can be aliases.

The separate npm audits counted flagged packages, including development tooling:

| Project | Before this maintenance | After the dependency updates |
| --- | --- | --- |
| Contact app | 22: 2 critical, 15 high, 4 moderate, 1 low | 0 flagged packages |
| QA dashboard | 16: 12 high, 3 moderate, 1 low | 0 flagged packages |

Both post-update audits were run on November 30 with development dependencies included. These npm counts should not be added to the Java advisory count or presented as distinct CVEs.

## Why the dependency set needed another review

Advisories can be published after a dependency version was selected, and later fixes can address gaps in earlier fixes. The following dated examples explain part of the maintenance need; they are not a claim that every baseline match was newly introduced or exploitable here.

| Upstream publication | Issue and relevant conditions | Update selected |
| --- | --- | --- |
| [Vite advisory, April 6](https://github.com/advisories/GHSA-4w7w-66w2-5vf9) | Development-server path traversal involving source maps; exposure depends on server access and sensitive files | Vite 7.3.8 in both frontends |
| [Vitest advisory, May 19](https://github.com/advisories/GHSA-5xrq-8626-4rwp) | File access/execution risks involving the UI/API server, including Windows-specific paths | Vitest 4.1.12 and matching coverage tooling |
| [React Router advisory, July 22](https://github.com/advisories/GHSA-wrjc-x8rr-h8h6) | An incomplete earlier redirect fix left unsafe navigation cases involving attacker-supplied paths | Router and Router DOM 7.18.7 |
| [Zod advisory, October 1](https://github.com/advisories/GHSA-mrhx-c7xc-m3w5) | Excessive memory use during validation of oversized collections | Zod 4.6.7 and compatible form resolvers |
| [PostgreSQL JDBC advisory, November 23](https://github.com/pgjdbc/pgjdbc/security/advisories/GHSA-3mrw-838h-x9j9) | Certain TLS, service, and DataSource settings failed to enforce the requested protection | PostgreSQL JDBC 42.7.15 |
| [Jackson 2.21.9 release, November 24](https://github.com/FasterXML/jackson/wiki/Jackson-Release-2.21.9) | Additional parser constraints and deserialization checks; this date is a release date | Jackson 2.21.9 BOM, alongside Jackson 3.1.9 |

The lockfiles were regenerated against the updated direct dependencies, so transitive development packages were updated too. The complete npm audits now run as required CI checks.

## Changes to the 17 originally affected records

The [Maven configuration](../../pom.xml) moves to Spring Boot 4.0.10 and its coordinated framework versions, with explicit updates where needed. The following table maps every originally affected report entry to the resolved dependency change. It records remediation actions; the fresh Dependency-Check result remains a separate validation requirement.

| Original report entry | Original version | Updated version or removal |
| --- | --- | --- |
| AssertJ Core | 3.27.6 | 3.27.7 |
| HttpClient embedded in docker-java transport | 5.5.1 | Removed with Testcontainers/docker-java |
| HttpCore embedded in docker-java transport | 5.3.6 | Removed with Testcontainers/docker-java |
| Jackson Core, 3.x | 3.0.3 | 3.1.9 |
| Jackson Databind, 2.x | 2.20.1 | 2.21.9 |
| Jackson Databind, 3.x | 3.0.3 | 3.1.9 |
| Log4j API | 2.25.3 | 2.25.5 |
| PostgreSQL JDBC | 42.7.8 | 42.7.15 |
| Spring Boot Data JPA | 4.0.1 | 4.0.10 |
| Spring Boot SQL | 4.0.1 | 4.0.10 |
| Spring Boot Web Server | 4.0.1 | 4.0.10 |
| Spring Core | 7.0.2 | 7.0.11 |
| Spring Data JPA | 4.0.1 | 4.0.9 |
| Spring Security Core | 7.0.2 | 7.0.9 |
| DOMPurify in Swagger UI's standard bundle | 3.2.6 | 3.4.17 through Swagger UI 5.36.0 |
| DOMPurify in Swagger UI's ES bundle | 3.2.6 | 3.4.17 through Swagger UI 5.36.0 |
| Tomcat Embed Core | 11.0.15 | 11.0.29 |

Simply overriding normal Apache HTTP dependencies would not replace the relocated classes inside docker-java's bundled transport. The [upstream Testcontainers issue](https://github.com/testcontainers/testcontainers-java/issues/11973) documents that dependency problem. This repository removes the Java Docker client path and keeps real PostgreSQL testing through a job-owned PostgreSQL service.

The test support requires an explicit service URL and credentials, creates a uniquely named database per test JVM, and fails if configuration or connection setup fails. Database isolation preserves existing Flyway migrations, including their constraint checks and `pgcrypto` setup. The test role needs `CREATEDB`; the service must be disposable. Java does not drop a supplied database, and the job removes its service afterward. [PostgreSQL test setup](../operations/postgresql-tests.md) documents the lifecycle. No new advisory suppressions were added to hide these records.

## Correcting the CI contract and its presentation

The archived Windows and Ubuntu jobs intentionally selected different test scopes:

| Archived scope | Displayed / actual Surefire executions | JaCoCo covered / total lines |
| --- | ---: | ---: |
| Ubuntu, JDK 17 and 21: full PostgreSQL scope | 1,088 displayed; 1,113 executed | 2,673 / 2,912 — 91.8% |
| Windows, JDK 17 and 21: portable H2 scope | 858 displayed and executed | 2,170 / 2,912 — 74.5% |

Both Windows JDK reports had identical line coverage. The observed difference was between scopes. Test counts do not determine coverage: tests can exercise overlapping lines, and the omitted integration paths matter. The [archived Surefire artifact](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46498211604/artifacts/15419856249) reveals a separate reporting defect: `SpaControllerTest` declares `tests="0"` while containing 25 executed nested testcases. Summing suite counters therefore displayed 1,088 instead of Maven's logged 1,113. Another six successful Failsafe executions were omitted altogether, making the actual baseline total **1,119** for the final verification invocation. The corrected reporter counts testcase execution records once, reads their outcomes, combines Surefire and Failsafe, and identifies each job's scope. Missing records and inconsistent reports fail validation.

The displayed percentage is JaCoCo **line** coverage. The existing Maven gates use **instruction** coverage, at 80% for the full scope and 75% for the portable scope. Those are different counters; a displayed 74.5% line result does not by itself establish an instruction-gate failure. The thresholds were not lowered to make this maintenance pass.

PIT mutation testing and the Maven dependency scan run once on the canonical Ubuntu/JDK 21 job. The other jobs check platform/JDK compatibility and explicitly state why those checks are skipped. A missing required report is an error, not an inferred skip. Failed checks remain failed even when a partial report exists; an absent NVD key leaves security validation incomplete and blocks publication. Mutation reporting separates detected, killed, survived, and uncovered mutations instead of treating every non-killed outcome as uncovered.

The workflow's fallback retry previously allowed a failed verification to be retried with quality checks disabled. That path is removed. Reporting now consumes actual step outcomes, rejects malformed reports, and does not substitute demonstration data or zero values for unavailable measurements. Required checks gate publication, and badges use the canonical report from the validated revision. See the [pipeline](../ci-cd/pipeline.md), [report definitions](../ci-cd/quality-reports.md), and [reporting regression tests](../../scripts/tests/test_ci_metrics_summary.py).

## Validation evidence and remaining proof

The following status is deliberately bounded to evidence collected during this pass. Replace pending entries only after the corresponding complete run and retain its revision and report artifacts.

| Check | Evidence/status on November 30 |
| --- | --- |
| Contact app npm audit | **Passed:** 0 findings, including development dependencies |
| QA dashboard npm audit | **Passed:** 0 findings, including development dependencies |
| Frontend production builds | **Passed:** both projects built with the updated lockfiles |
| Portable Java verification before the final database-support change | **Passed:** 858 tests; no failures/errors/skips; Checkstyle, SpotBugs, and instruction-coverage gate passed |
| Reporting/workflow failure controls | **Passed:** tests exercise explicit skips, missing/malformed reports, and failed build commands |
| Resolved Maven coordinates, OSV batch query | **Passed:** 172 package/version pairs queried; 0 returned vulnerable packages. This checks coordinates, not embedded JavaScript or shaded classes, and does not replace Dependency-Check. |
| Full PostgreSQL verification | **Passed** at revision `90d9f96`, JDK 21 / PostgreSQL 16.16: 1,130 Surefire + 6 Failsafe = **1,136** executions; 0 failures/errors/skips. Line coverage remains 2,673/2,912; instruction coverage 10,234/11,194 passed the 80% gate. Checkstyle and SpotBugs reported 0 violations/bugs. |
| Final canonical PIT run | **Pending:** record detected/total mutations and threshold result |
| Fresh Maven Dependency-Check scan | **Pending:** record scanner version, scan completion, and affected-record/advisory counts |

The 17 additional Surefire executions relative to the actual baseline are 16 PostgreSQL-support validation cases and one Swagger UI asset regression case. The first integrated run had 13 support cases plus the Swagger case (1,127 Surefire executions); its failed database-isolation attempt is not counted as a successful full verification.

Reproduce the npm checks with `npm ci --ignore-scripts` followed by `npm audit --audit-level=low` in each frontend directory. Use the documented PostgreSQL service setup for the full Java checks. Until the final Maven scan completes, this record makes no claim that all 197 original matches have disappeared or that the Maven dependency set has zero remaining findings.
