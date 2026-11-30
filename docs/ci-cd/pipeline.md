# CI/CD pipeline

The [Java CI workflow](../../.github/workflows/java-ci.yml) separates compatibility tests from the security and mutation checks that only need to run once per revision. Every required failure remains a failure. There is no retry that disables a failed quality gate.

## Jobs and triggers

| Job | When it runs | Scope |
| --- | --- | --- |
| `report-tests` | Code pushes and pull requests to `main`/`master`, manual dispatch, releases | Regression tests for report parsing, states, and workflow failure handling. |
| `frontend-security` | Same triggers, once per frontend | `npm ci --ignore-scripts`, `npm audit --audit-level=low`, and production builds for both frontends; the application also runs its Vitest regression suite with two workers. Audits cover locked production **and development** dependencies. |
| `build-test` | Same triggers | Ubuntu and Windows on JDK 17 and 21. Each job builds the application and runs its declared test scope, Checkstyle, SpotBugs, and JaCoCo. |
| Canonical checks within `build-test` | Ubuntu / JDK 21 only | Required PITest mutation check and OWASP Dependency-Check scan, each in its own step with a recorded outcome. |
| `publish-badges` | Successful default-branch push | Publishes the canonical reports only after **all** matrix jobs, frontend audits, and reporting tests pass. Refuses to overwrite badges if the branch has advanced. |
| `container-test` and `docker-build` | Manual dispatch with `full_validation=true`, or a published release | Portable tests inside a Maven container; application Docker build and health checks. They do not repeat PIT or dependency scanning. |
| `release-artifacts` | Published release after all required validation | Packages the already-tested source, produces release notes, and uploads the JAR. Docker images are published only for a release. |

Documentation-only and generated-badge-only updates do not queue the normal Java workflow. Concurrency cancels superseded runs on the same ref, except releases. Ordinary report artifacts expire after seven days; release JARs after thirty days.

The automatic self-hosted mutation lane was removed: it duplicated the hosted check and could retry with mutation disabled. The authoritative mutation result is now the explicitly named Ubuntu / JDK 21 step. No private runner is used by this workflow.

### Manual and hub validation

In Actions, select **Java CI → Run workflow**. Leave `full_validation` off for the normal compatibility, security, mutation, and reporting checks. Enable it when testing the Maven container or deployable Docker image.

[`Hub: Java CI`](../../.github/workflows/java-ci-dispatch.yml) is a small wrapper around the same reusable workflow. Its supported input is now `full_validation`. External dispatchers must migrate from the former generic-template inputs. The removed switches either had no effect, allowed gates to be bypassed, or described unsupported tools. The hub no longer maintains separate coverage arithmetic or a separate definition of success.

## Test and coverage scopes

| Scope | Jobs | Tests included | Deliberately excluded |
| --- | --- | --- | --- |
| `full-postgres` | Ubuntu, JDK 17 and 21 | Surefire tests plus Failsafe `*IT` integration tests against an explicit PostgreSQL 16 service | The separate `legacy-singleton` profile |
| `portable-h2` | Windows, JDK 17 and 21; explicit Maven-container check | Tests supported without a PostgreSQL service | Failsafe integration tests and the PostgreSQL-backed application, actuator, controller, security-integration, and service-bean suites named by the compatibility `skip-testcontainers` profile |

GitHub Actions starts one ephemeral PostgreSQL 16 service for each Ubuntu job and no service for Windows. It publishes the database on a random loopback port and supplies `TEST_POSTGRES_URL`, `TEST_POSTGRES_USER`, and `TEST_POSTGRES_PASSWORD` to Surefire, Failsafe, and PIT. Each test JVM creates a separate generated database inside that disposable service. The supplied URL identifies the dedicated control database used to create it; the login needs CREATEDB privileges. Generated databases remain until the service owner tears down the cluster. The service remains alive through mutation testing and GitHub tears it down at job completion. The fixed credentials belong only to this disposable cluster; no application or production database credentials are used.

Windows hosted runners cannot run the Linux PostgreSQL service. The summary therefore names the smaller scope and its exclusions. The historical `skip-testcontainers` profile and `skipTestcontainersTests` property are retained as compatibility selectors; the Java Testcontainers dependency is no longer required. [PostgreSQL test setup and ownership](../operations/postgresql-tests.md). Tests excluded before discovery are **not** reported by JUnit as skipped; the scope explanation accounts for them separately.

**Coverage is executed production code, not a percentage of tests that ran.** Two jobs can run the same number of tests and still execute different branches. Different suite selection, database behavior, OS behavior, or JDK behavior can change the numerator. Compare the covered/total line counts and declared scope on the same revision before attributing the difference to a reporting error.

JaCoCo's displayed **line coverage** comes from the report's top-level `LINE` counter. The existing Maven gate checks **instruction coverage**, with an 80% full-suite threshold and a 75% portable-profile threshold. The portable gate also excludes application/bootstrap, API, and configuration code as configured in `pom.xml`; the displayed report still describes the whole production report scope. These are different measurements, and a line percentage must not be presented as the instruction gate result. See [JaCoCo's check-counter definitions](https://www.jacoco.org/jacoco/trunk/doc/check-mojo.html).

Only the complete Ubuntu / JDK 21 report is uploaded to Codecov. The reduced Windows reports remain in their job artifacts, so they can be inspected without mixing different test scopes into the repository-wide coverage signal.

## Failure and skip behavior

The initial matrix build uses `-Ddependency.check.skip=true -Dpit.skip=true` because these checks are assigned to named, required steps on Ubuntu / JDK 21. That is a scheduling choice made **before** execution. A failed build is never rerun with weaker settings.

PIT and Dependency-Check run independently after a successful canonical build. A failed mutation check does not suppress the dependency scan. The final job still fails if either check fails. A successful command must also produce its expected report.

| Observation | Report state |
| --- | --- |
| Required command and valid report succeed | Passed, with measured counts |
| Tool or threshold fails | Failed; any available counts remain evidence of that failed attempt |
| Check is assigned to the canonical job instead | Skipped, with the named canonical job and reason |
| Build prerequisites fail or the job is cancelled | Skipped/cancelled with the prerequisite reason; no successful measurement is invented |
| A supposedly successful command has a missing or malformed report | Reporting error; never “likely skipped” or zero findings |

`NVD_API_KEY` is required for the canonical dependency gate. If it is unavailable (including an untrusted fork PR without secrets), the summary explicitly says the scan did not run, and a required workflow step fails. A maintainer must run the trusted revision with the repository secret before publication. Security validation is never inferred from an unavailable scan. The key is passed through the environment, not shell `eval` or a printed command line.

OWASP's failure threshold remains CVSS 7.0. The two npm audits fail on any reported severity, including development tools. These policies measure known advisory findings; they are not proof that a dependency contains no undiscovered vulnerabilities.

The canonical dependency step restores only `.owasp-cache`, the public advisory database, using a Dependency-Check 13 and runner-OS cache prefix. Each run and retry gets a distinct save key. The scan still evaluates the current revision's dependencies and retains the scanner's normal auto-update behavior and four-hour NVD validity setting from `pom.xml`; restoring a cache does not reset the feed's timestamps or establish a security pass. Quality reports are never cached. The first run with a new engine/cache prefix downloads the full feed and can take longer; subsequent runs can reuse the database and refresh it when due.

## Local commands

| Command | Purpose |
| --- | --- |
| `mvn -B -ntp -DskipITs=false verify` | Full local validation, including PostgreSQL integration tests, PIT, and Dependency-Check. First provision the [explicit test database](../operations/postgresql-tests.md) and export its three connection variables; advisory feeds must be available. |
| `mvn -B -ntp -Ddependency.check.skip=true -Dpit.skip=true -DskipITs=false clean verify` | Reproduce the Ubuntu compatibility/static-analysis build before running its separately scheduled checks. |
| `mvn -B -ntp -Ddependency.check.skip=true -Dpit.skip=true -DskipITs=true -DskipTestcontainersTests=true clean verify` | Reproduce the portable Windows/H2 scope. Does not claim full security or mutation validation. |
| `mvn -B -ntp -Dpit.skip=false org.pitest:pitest-maven:mutationCoverage` | Run the configured mutation gate after compiling tests. |
| `mvn -B -ntp -Ddependency.check.skip=false org.owasp:dependency-check-maven:aggregate` | Run the configured dependency gate with `NVD_API_KEY` in the environment. |
| `npm ci --ignore-scripts && npm audit --audit-level=low` | Audit a frontend's exact lockfile, from either UI directory. |
| `python -m unittest discover -s scripts/tests -p 'test_ci*.py'` | Test report and workflow contracts; install `PyYAML==6.0.3` first. |

## Other security workflows

[CodeQL](../../.github/workflows/codeql.yml) runs a Java security-and-quality analysis on relevant pushes/pull requests, weekly, and on manual dispatch. [API fuzzing](../../.github/workflows/api-fuzzing.yml) and [ZAP](../../.github/workflows/zap-scan.yml) independently exercise a running application; they do not wait for the Java matrix and are not evidence that its checks passed. All have their own visible results. Documentation-only and badge-only updates do not start the API/ZAP workflows.

API fuzzing pins Schemathesis 4.34.4 and selects both `not_a_server_error` and `response_schema_conformance` in one explicit check list. Its per-request timeout is **10 seconds**; [Schemathesis v4 changed the units from milliseconds to seconds](https://schemathesis.readthedocs.io/en/stable/migration/). All default generation phases and modes remain enabled. The workflow generates `target/schemathesis-reports/junit.xml` plus incremental `events.ndjson` with `--report junit,ndjson` and explicit report paths. It preserves those reports and console output for seven days. Incremental events can identify the failing request even when interruption prevents the final JUnit report from being written.

The fuzzing summary separates exit 0 success, exit 1 failed checks **or request execution errors**, exit 2 execution/configuration errors, interruption/cancellation, and checks skipped because prerequisites failed. Exit 1 alone is not a vulnerability finding: a network read timeout also uses that exit code. Success requires actual, non-skipped JUnit execution records with no contradictory failure/error evidence. A separate 15-minute process deadline exits 124 and reports **Timed out**, leaving cleanup/report time inside the 20-minute job budget. An incomplete scan is never treated as passed, and no native time-budget option is used to truncate tests successfully. See the [upstream CLI and exit-code contract](https://schemathesis.readthedocs.io/en/stable/reference/cli/).

Both API scanners exercise **public and unauthenticated responses**. Authentication stays enabled, so protected routes can return 401/403; passing these scans does not establish coverage of authenticated business operations. Use their request-level reports to assess the actual scope. The API fuzzer retains the application's default rate limits and reports any resulting 429 coverage warnings.

Only the **ZAP API job** launches its disposable application with finite throughput capacities of **10,000 requests per 60 seconds** for each login, registration, and API bucket, using explicit command-line configuration. Production defaults, the baseline/browser job, and the API fuzzer remain unchanged. This fixture lets the scanner exercise request handling within its existing deadline without the application's much smaller production limits dominating its response comparisons. It does **not** validate production throttle thresholds; the existing rate-limit unit checks and real-container `RateLimitResponseIT` remain the separate evidence for those controls.

The ZAP hook reads the target site's [official response-code statistics](https://www.zaproxy.org/docs/internal-statistics/) before shutdown. Its version 2 completion metadata must contain valid numeric counts and positive observed traffic. Missing, malformed, or unavailable telemetry cannot mean zero throttled requests. **Any HTTP 429 response makes this throughput scan inconclusive and failed**, even if the scanner itself exits successfully. Configured FAIL findings take precedence and remain visible alongside the coverage problem. The summary shows measured response counts and the scan-only capacities.

This separation follows an observed blocking rule 40018 alert whose attached comparison response was 429; [upstream issue 8652](https://github.com/zaproxy/zaproxy/issues/8652) documents response-comparison interference from intermittent throttling. The original alert and its failed run remain evidence. Changing the fixture does not establish that an SQL-injection application defect was found or fixed, and no rule, finding, or FAIL policy is suppressed. A fresh completed scan under the disclosed fixture is required.

ZAP preserves the existing `.zap/rules.tsv` policy. Both ZAP actions set `fail_action: true`; the documented `-I` option leaves WARN findings visible and informational while configured FAIL findings and execution errors fail CI. The inherited action default suppressed FAIL results, so a prior green action alone was insufficient evidence that the configured policy passed. See the [official API scan options](https://www.zaproxy.org/docs/docker/api-scan/).

Both ZAP jobs launch the packaged application with **`--csp.relaxed=false`**, explicitly overriding the development profile's relaxed CSP. This selects the production-strength content-security policy while retaining the declared disposable database and DAST service setup. The scan rules remain unchanged; CSP findings must be fixed in the application rather than hidden by a relaxed scan policy.

The existing baseline job also runs a focused Chromium check against that **already-running packaged application**, using `CSP_BASE_URL=http://127.0.0.1:8080` and `playwright.csp.config.ts`. This configuration does not start Vite. Node 22 and the lockfile-installed Playwright version install Chromium with the [official CI installation command](https://playwright.dev/docs/ci-intro); setup and execution have separate bounded steps. Browser CSP enforcement stays enabled. The summary reads actual execution records and elapsed time from Playwright's JSON report, requires every selected test to execute and pass without retries, and rejects missing or contradictory report evidence. It never substitutes an assumed test count.

Only this browser-bearing baseline job is pinned to **`ubuntu-24.04`**, supported by the locked Playwright 1.57 browser dependencies. The hosted `ubuntu-latest` image moved to Ubuntu 26.04, where that installer explicitly rejects the operating system before any browser test runs. The Java compatibility matrix and API scan keep their existing latest-runner scope. This pin makes the browser/OS pairing explicit without changing browser versions or weakening a gate; review the pairing when upgrading Playwright. GitHub documents the [available runner images and moving latest labels](https://github.com/actions/runner-images#available-images).

The `csp-browser-report` artifact retains available HTML/JSON reports, traces, and screenshots for seven days, including after a failure. It is uploaded immediately after the browser check, before ZAP starts, so browser diagnostics are available while the independent scan runs. CSP violation records include source locations and browser-provided samples to help distinguish application behavior from deliberate negative probes. The negative checks cover both directly inserted untrusted content and an allowed empty style element later filled with untrusted CSS; allowing empty content must not authorize its replacement. ZAP still runs if browser validation fails after a successful application startup, so both independent results remain available and either failure keeps the baseline job failed. If a local environment cannot start Chromium because it prohibits the browser's required IPC, this hosted check is the browser validation path; successful header-only checks do not establish that dynamically styled controls work under CSP.

The API scan uses [official ZAP hooks](https://www.zaproxy.org/docs/docker/scan-hooks/) to set and verify a **10-second read/connect timeout**, record numeric progress, and establish completion of the full active scan and passive queue. It has a 20-minute action deadline within its 30-minute job budget so summary and artifact steps can still run. The completion gate requires measured rule counts, JSON/HTML reports, a successful action, and complete active/passive phases. It rejects native scan/rule duration limits because those can stop validation early. No scan rule or generation phase is removed. Cancellation, deadline expiry, missing evidence, and configured FAIL findings remain failed; available partial reports and `zap-api-state.json` are retained for seven days. The earlier 30-minute API cancellation contained no completed findings report and is an incomplete validation attempt, not a measured vulnerability result.

The separate [Claude Code Review integration](../../.github/workflows/claude-code-review.yml) runs only through **Actions → Claude Code Review → Run workflow**, with an explicitly supplied pull request number. The workflow validates the number and confirms that the PR exists in this repository before invoking the review. It does not start automatically on PR creation or updates. The separate mention-triggered `claude.yml` workflow remains an opt-in interaction.

A manually requested review retains its own failure status. A missing review credential fails before invoking the action and states that no review ran. After an action failure, the summary records only allowlisted SDK assistant error codes, result subtypes, and bounded numeric/boolean metadata from the action's declared `execution_file` output. Unknown or unreadable output remains an unknown cause; zero model usage does not establish an authentication problem. The diagnostic step does not publish raw transcripts, error strings, or tool output. The upstream action exposes an existing execution file in its [failure handler](https://github.com/anthropics/claude-code-action/blob/v1/src/entrypoints/run.ts); diagnostic values follow the [SDK message contract](https://code.claude.com/docs/en/agent-sdk/typescript#sdkassistantmessage).

Build jobs have read-only repository permissions. The badge and release jobs receive the narrowly scoped write permissions they need. PR builds do not publish badges or Docker images. Maven and npm caches contain downloaded dependencies; old quality reports are not reused as evidence for a new revision.

Action wrappers use supported Node 24 releases on GitHub-hosted runners; the application toolchains remain Node 22, JDK 17/21, and Python 3.12. Matrix check names are stable. Each matrix summary points to the canonical Ubuntu / JDK 21 mutation and dependency checks, and optional graph labels state their default-branch, full-validation, or published-release condition. A configured NVD credential produces a successful validation step; a missing credential still blocks the security gate and publication.

## CI/CD flow diagram

```mermaid
flowchart TD
    A[Code change or explicit run] --> B[Compatibility matrix]
    A --> C[Both npm audits]
    A --> D[Reporting regression tests]
    B --> E[Canonical mutation and dependency checks]
    E --> F{Required checks passed?}
    C --> F
    D --> F
    F -->|No| G[Failed run with reports]
    F -->|Yes, default branch push| H[Publish verified badges]
    F -->|Yes, full validation or release| I[Container validation]
    I --> J{Published release?}
    J -->|Yes| K[Release artifacts]
```

## Self-hosted mutation runner setup

There is no automatic self-hosted CI job. For a deliberate local mutation experiment, install JDK 17 or 21 and Maven, provision the [test PostgreSQL service](../operations/postgresql-tests.md), build the tests, and run the PIT command above while the same service remains alive. Keep that experiment's reports separate from the hosted authoritative result.
