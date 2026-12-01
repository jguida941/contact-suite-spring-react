# November 2026 maintenance: detailed technical evidence

This is the supporting record for the [maintenance report](2026-11-coursework-maintenance.md). It preserves the original investigation, intermediate verification checkpoints, final results, and artifact identities in one place for audit and reproduction.

**Review date: 2026-11-30.** This maintenance pass updates the dependencies, response handling, and quality reporting of an older coursework project. The results below identify the revision and scope actually verified. A successful dependency audit describes the packages and advisory database examined at that time; it is not a guarantee that the application has no security defects.

**Status:** application merged; default-branch verification and badge publication complete. See the [final PR results](#final-pr-verification-and-retained-findings) and [separate default-branch verification](#default-branch-verification).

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

The completed [updated Java CI run](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46509994293) scanned the updated dependency set with Dependency-Check 13.0.0. Its [verification record](dependency-verification-2026-11-30.json) preserves all 111 scanned records, package identifiers, checksums, source revision, and advisory-data timestamps.

| Measurement | Original dependency set | Updated dependency set |
| --- | ---: | ---: |
| Scanned dependency records | 127 | 111 |
| Affected dependency records | 17 | 0 |
| Dependency/advisory matches | 197 | 0 |
| Distinct advisory IDs | 145 | 0 |

The reduced inventory follows dependency removal and updates; it is not a smaller selected test scope. Test dependencies remain included. NVD and RetireJS analysis completed, NVD data was checked at 21:15:29 UTC, and the report was generated at 21:15:42 UTC. There were no reported analysis exceptions or suppressed findings. The supplementary Sonatype OSSIndex analyzer was unavailable without its token; the zero result applies to the sources and inventory actually examined, alongside the separate OSV coordinate audit below.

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

The [Maven configuration](../../pom.xml) moves to Spring Boot 4.0.10 and its coordinated framework versions, with explicit updates where needed. The following table maps every originally affected report entry to the resolved dependency change. The completed scan above verifies the resulting inventory separately from this remediation map.

| Original report entry | Original version | Original matches | Updated version or removal |
| --- | --- | ---: | --- |
| AssertJ Core | 3.27.6 | 1 | 3.27.7 |
| HttpClient embedded in docker-java transport | 5.5.1 | 2 | Removed with Testcontainers/docker-java |
| HttpCore embedded in docker-java transport | 5.3.6 | 2 | Removed with Testcontainers/docker-java |
| Jackson Core, 3.x | 3.0.3 | 1 | 3.1.9 |
| Jackson Databind, 2.x | 2.20.1 | 4 | 2.21.9 |
| Jackson Databind, 3.x | 3.0.3 | 8 | 3.1.9 |
| Log4j API | 2.25.3 | 3 | 2.25.5 |
| PostgreSQL JDBC | 42.7.8 | 2 | 42.7.15 |
| Spring Boot Data JPA | 4.0.1 | 13 | 4.0.10 |
| Spring Boot SQL | 4.0.1 | 12 | 4.0.10 |
| Spring Boot Web Server | 4.0.1 | 12 | 4.0.10 |
| Spring Core | 7.0.2 | 38 | 7.0.11 |
| Spring Data JPA | 4.0.1 | 1 | 4.0.9 |
| Spring Security Core | 7.0.2 | 20 | 7.0.9 |
| DOMPurify in Swagger UI's standard bundle | 3.2.6 | 22 | 3.4.17 through Swagger UI 5.36.0 |
| DOMPurify in Swagger UI's ES bundle | 3.2.6 | 22 | 3.4.17 through Swagger UI 5.36.0 |
| Tomcat Embed Core | 11.0.15 | 34 | 11.0.29 |

Simply overriding normal Apache HTTP dependencies would not replace the relocated classes inside docker-java's bundled transport. The [upstream Testcontainers issue](https://github.com/testcontainers/testcontainers-java/issues/11973) documents that dependency problem. This repository removes the Java Docker client path and keeps real PostgreSQL testing through a job-owned PostgreSQL service.

The test support requires an explicit service URL and credentials, creates a uniquely named database per test JVM, and fails if configuration or connection setup fails. Database isolation preserves existing Flyway migrations, including their constraint checks and `pgcrypto` setup. The test role needs `CREATEDB`; the service must be disposable. Java does not drop a supplied database, and the job removes its service afterward. [PostgreSQL test setup](../operations/postgresql-tests.md) documents the lifecycle. No new advisory suppressions were added to hide these records.

PostgreSQL duplicate-key messages during testing are expected for the controller tests named `createContact_duplicateId_returns409`, `createTask_duplicateId_returns409`, `createProject_duplicateId_returns409`, and `createAppointment_duplicateId_returns409`. Each first creates a record, then repeats its ID and asserts HTTP 409 with the conflict message. All four passed in the hosted reports. The repeated IDs `106` and `109` in the 21:00:58–21:01:45 UTC service log occurred during PIT, which repeats tests against mutated code. These SQL rejections confirm the uniqueness constraints; they are not test failures or evidence of database isolation collisions. The logs do not identify each individual mutant, so no per-mutant attribution is claimed.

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

The summary retains the original coverage and mutation bars, colored severity counts, and status icons. Its table contains concise measurements; scope descriptions, exact skip reasons, test-runner breakdown, and counting definitions sit below it. Skipped compatibility-job rows point to Ubuntu / JDK 21, where the actual mutation and dependency reports are produced. Container validation is an explicit full-validation/release action, release packaging requires a published release, and badge publication runs only after verified default-branch pushes. Those conditions do not disable the pull request's testing or dependency gates.

The inherited Claude review workflow ran automatically whenever a pull request opened or changed. It is now an explicit manual request for a validated pull-request number. Its diagnostics preserve the failed state and show only allowlisted error categories; they do not print transcripts or invent an authentication cause from an unclassified error.

The workflow actions now use supported Node 24 action runtimes, independently of the application's pinned Node 22 and Java 17/21 runtimes. This removes the inherited Node 20 action deprecation warnings without changing the platform compatibility matrix.

## Dynamic API validation

The first API-fuzzing attempt hit its job deadline. Its Schemathesis 4.34.4 output identified a configuration error: `--request-timeout=10000` means 10,000 **seconds**, not milliseconds. The corrected pinned command uses 10 seconds, retains the selected server-error and response-schema checks and all default generation phases, writes a stable JUnit report, and preserves scanner errors and incomplete-run outcomes. A process deadline leaves time for cleanup and report upload; reaching it is a failure, not a successful scan.

That corrected diagnostic run exposed an application defect: malformed multipart requests returned HTTP 500 from the JSON-only login, registration, and API-token endpoints. The application has no file-upload routes, so unused multipart parsing is disabled. Unsupported multipart requests now receive HTTP 415 JSON responses through normal media-type validation. Six real-container PostgreSQL integration cases first demonstrated three failures with the original setting, then passed after the change; the other three cases verify that JSON still reaches request validation. No security filter or database constraint was weakened.

The corrected scanner then exposed a separate response-handling defect. The custom [Tomcat error valve](../../src/main/java/contactapp/config/JsonErrorReportValve.java) attempted to overwrite application-owned error responses, including buffered HTTP 429 bodies written by the rate limiter. This could leave a mismatched content length or an incomplete gzip stream and make a client wait until its read deadline. The valve now respects Tomcat's content-written, error-ownership, and I/O-allowed checks before rendering a container error. Existing application responses keep their bodies and retry metadata. Four unit cases and two [real HTTP rate-limit cases](../../src/test/java/contactapp/api/RateLimitResponseIT.java) failed before the fix and passed afterward; the HTTP cases verify complete identity and gzip bodies and matching `Retry-After` data.

With that correction, a full local Schemathesis run at revision `4183296` completed in **67.71 seconds**, covering all **33 described operations**, all four default phases, and **4,580 generated cases**, with no reported failures or errors. This is a public, unauthenticated API scan. Its warnings remain meaningful: 30 operations returned only authentication denials, two were predominantly rate-limited, and 19 predominantly rejected generated input. The result does not establish authenticated business-operation coverage, and production authentication and rate limits remain enabled.

### ZAP findings and completion guarantees

The first hosted baseline scan reported a configured FAIL for missing `Permissions-Policy` on the home page, but the inherited action default did not fail the job. Both ZAP jobs now set `fail_action: true`. The existing rule policy is retained: non-informational findings in configured FAIL rules block, while `-I` allows warning-only results. Packaged ZAP excludes Informational-risk alerts before applying FAIL/WARN counting, even when their rule is configured FAIL; raw reports retain those observations for separate review. The `-l WARN` option controls display, not that exclusion. The active scan has a bounded request timeout and a separate action deadline; the summary requires actual active and passive completion evidence and nonempty reports. An interrupted scan cannot be reported as a pass. The hook is tested with ZAP's actual module loader as well as its lifecycle calls, and partial state and reports remain available for diagnosis.

Investigating that finding identified an application bug beyond the missing header. With request logging enabled, `/`, `/login`, and `/contacts` returned HTTP 200 with an **empty HTML body and no security headers**; direct `/index.html` and API responses were intact. Disabling logging in a controlled run restored both the body and headers. The metadata-only [request logger](../../src/main/java/contactapp/config/RequestLoggingFilter.java) unnecessarily cached the body, interfering with servlet-forward response commits. Removing those unused wrappers preserves logging, redaction, and correlation handling while leaving response ownership with the servlet chain. That logger correction did not change the configured header, authentication, or CSRF policies.

Seven [real HTTP/PostgreSQL cases](../../src/test/java/contactapp/security/SpaSecurityHeadersIT.java) reproduced three failures with the original logger, then passed with the fix. They verify nonempty forwarded HTML and configured headers, direct index access, public CSRF bootstrap, protected API authentication, and CSRF rejection. An additional unit regression verifies that logging does not delay a downstream response commit. The final hosted results below validate the integrated application; the earlier scan's false green is not reused as evidence.

At follow-up revision `254f61f`, the [hosted API fuzzer](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46522901321) completed **4,612 cases across 33 operations in 38.76 seconds**. Its terminal event records normal completion, and JUnit contains no failures, errors, or skipped records. The [ZAP API scan](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46522901363/job/142216143615) independently completed active and passive analysis with **0 FAIL, 3 WARN, and 121 PASS rules**. Its saved state verifies the 10-second timeout, zero native truncation limits, and 100% active progress. Warnings remain visible for the JavaScript-readable `XSRF-TOKEN`, missing Cross-Origin-Resource-Policy, and unexpected content types including the SPA root; this is a pass of the configured blocking policy, not a claim of zero findings.

The companion baseline scan correctly blocked that same revision on CSP rule 10055. Once the home page's body and headers were restored, it exposed a duplicate HTML meta policy containing `frame-ancestors` (unsupported in meta), plus inline-style permission in both header and meta policies. The DAST launch also inherited the relaxed development policy. Selecting `csp.relaxed=false` in both DAST launches exercises the production-strength policy while retaining disposable test data and the existing scanner rules.

The correction makes the HTTP header the sole CSP authority and removes the duplicate meta policy. Each SPA document receives a fresh, cryptographically generated **256-bit nonce**, shared with the header through the servlet request, including internal forwards. Trusted Radix viewport and scroll-lock styles receive that nonce. Sonner's static injected stylesheet and Swagger's static logo stylesheet use exact SHA-256 allowlists; contract tests compare them with the actual locked Sonner ESM export and resolved Swagger WebJar. Dependency updates that change those styles require a reviewed hash update. The strict policy does not permit arbitrary inline scripts or styles or `unsafe-eval`.

The first actual [hosted Chromium run at `cd685d1`](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46529329788/job/142238761051) passed the document/authentication checks and exercised login, menus, dialogs, contact creation, toast positioning, and the task-status select. It then blocked merge on two collected CSP events: Sonner 2.0.7 connects an empty style element before adding its approved CSS, and Zod probes `new Function` before falling back to normal validation. These are compatibility defects, not evidence that an untrusted script executed. The follow-up configures Zod's supported `jitless` mode before creating schemas and permits only the exact SHA-256 of Sonner's empty bootstrap state in addition to its exact stylesheet hash. The [HTML style-update algorithm](https://html.spec.whatwg.org/multipage/semantics.html#update-a-style-block) rechecks CSP when the child text changes, and [CSP hash matching](https://www.w3.org/TR/CSP3/#match-element-to-source-list) compares the current text. The strengthened browser regression must prove that connecting an empty style and then adding arbitrary CSS is still blocked, alongside the existing nonempty-style and script probes. It retains every positive-flow assertion and the strict policy. Browser traces and reports now upload before the independent ZAP scan so failures can be diagnosed promptly.

The [document handler](../../src/main/java/contactapp/config/SpaDocumentController.java) serves direct and forwarded entry points without caching, ETags, or Last-Modified validators. Conditional requests receive a new complete document and matching header, avoiding stale-body/new-nonce mismatches. Eight real HTTP/PostgreSQL cases verify document/header agreement, nonce freshness, authentication, and CSRF behavior. The frontend nonce contracts, production build, and complete npm audit pass.

The baseline job also requires a [packaged-browser regression](../../ui/contact-app/security-e2e/csp.spec.ts). It exercises public and normal-user flows for login, menus, dialogs, selects, toast styling, and Swagger, and proves that untrusted inline style/script probes are blocked. It targets the running JAR rather than a Vite development server, retains browser enforcement, and rejects missing or incomplete execution reports. AdminDashboard browser coverage is outside this focused test. Local Chrome could not start because the workspace denied its required IPC socket, so actual hosted Playwright execution and the corrected ZAP scan were required before merge; their final results appear below.

### Interpreting the API scan's registration alert

At revision `48d5a0a`, the [hosted Chromium gate](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46531403214/job/142245971678) passed all three cases in 7.41 seconds, including the complete normal-user/Swagger flow and the empty-style-to-untrusted-text rejection. Its baseline scan passed with 0 FAIL, 2 WARN, and 68 PASS rules. The companion [API scan](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46531403214/job/142245972435) completed but correctly failed on SQL-injection heuristic 40018 for registration; the attached comparison response was HTTP 429. Its original report is retained as a failed result, not overwritten by the earlier successful scans.

Source review found that registration uses Spring Data's derived username/email queries and entity persistence, with bound parameters. The saved PostgreSQL log also shows the username as parameter `$1`. A rate-limited request returns before the controller and query path. ZAP's [upstream issue 8652](https://github.com/zaproxy/zaproxy/issues/8652) documents false alerts from intermittent error responses in this comparison heuristic. These observations support investigating rate-limit interference; they do not establish a reproduced SQL-injection exploit or a completed controlled payload replay. No SQL query was rewritten, no SQL-injection rule was disabled, and this maintenance does not label the alert as a reproduced-and-fixed application injection flaw.

The scan fixture now distinguishes throughput validation from production throttle testing. Only the disposable ZAP API process uses finite capacities of 10,000 requests per 60 seconds per bucket. Production capacities remain 5 login attempts per IP, 3 registrations per IP, and 100 API requests per authenticated user, each with a 60-second refill period; the baseline/browser job, fuzzer, and dedicated rate-limit tests keep their existing configuration. Pacing every scanner request below the registration threshold would not fit the bounded scan window. The API hook therefore records the target's actual response-code counters, requires positive observed traffic, and treats any HTTP 429 as inconclusive coverage and a failed gate. Missing or malformed statistics also fail. Non-informational findings in configured FAIL rules remain visible and blocking even when coverage is inconclusive. A fresh complete scan under this disclosed fixture was required before merge; its measured result appears below.

The same review identified an independent storage-boundary defect: username DTOs accepted U+0000, which the saved PostgreSQL log shows was rejected as an invalid text parameter. Registration and login/token username validation now reject only that unsupported character, retaining ordinary apostrophes and Unicode. The pattern is explicitly anchored so the published OpenAPI constraint also uses the intended whole-string restriction. In-process validation regressions demonstrate the boundary before and after the change. The saved scan did not preserve a corresponding HTTP response, so this finding is not described as a reproduced HTTP 500 or as proof of SQL injection.

The [next API scan at `effb0bd`](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46534865700/job/142258013300) completed with **14,412 observed responses and zero HTTP 429s**. It still reported rule 40018 on the registration email and username fields; both attached responses were HTTP 400. This evidence rules out rate limiting as the explanation for that run. Its report preserves the scanner's comparison description but not the complete pair of response bodies, so the finding remains a failed result rather than a conclusively classified false positive.

An ordinary-input, in-process regression then demonstrated an independent response-contract defect: six valid usernames, each submitted with the same invalid email and short password, produced the same three validation failures but three different public messages. Both exception handlers selected the first error from provider-dependent iteration order. The correction sorts the formatted field/message pairs before selecting the single response message, preserving the existing JSON schema, HTTP 400 status, and every validation constraint. The regression also reverses provider order for both request-body and constraint-violation handlers. It uses no HTTP requests, database access, or SQL-shaped input. Deterministic validation is a proven application fix. The fresh complete scan below evaluates the revised build with rule 40018 still enabled; unavailable historical comparison bodies prevent a conclusive retrospective classification of the earlier alerts.

## Earlier verification checkpoints

These rows preserve earlier verification snapshots, not the final revision's counts. The final PR verification follows this table and is also recorded in [PR #43](https://github.com/jguida941/contact-suite-spring-react/pull/43); earlier successful snapshots do not substitute for checking a later source revision.

| Check | Evidence/status on November 30 |
| --- | --- |
| Contact app npm audit | **Passed:** 0 findings, including development dependencies |
| QA dashboard npm audit | **Passed:** 0 findings, including development dependencies |
| Frontend production builds | **Passed:** both projects built with the updated lockfiles |
| Hosted Windows / JDK 17 and 21 verification at `fa9691f` | **Passed:** 874 executions in each job; no failures/errors/skips; line coverage 2,170/2,912 (74.5%) in both. Static analysis and the existing portable instruction-coverage gate passed. |
| Reporting/workflow failure controls | **Passed:** 61 regression tests exercise explicit skips, missing/malformed reports, failed build commands, scanner completion, the official ZAP hook loader, strict DAST configuration, browser-report validation, and missing/throttled response-statistics failures. Actionlint also passed. |
| Resolved Maven coordinates, OSV batch query | **Passed:** 172 package/version pairs queried; 0 returned vulnerable packages. This checks coordinates, not embedded JavaScript or shaded classes, and does not replace Dependency-Check. |
| Hosted full PostgreSQL verification | **Passed** at revision `fa9691f`, Ubuntu / JDK 17 and 21: 1,130 Surefire + 6 Failsafe = **1,136** executions in each job; 0 failures/errors/skips. Line coverage remains 2,673/2,912; instruction coverage 10,234/11,194 passed the 80% gate. Checkstyle and SpotBugs reported 0 violations/bugs. The local JDK 21 / PostgreSQL 16.16 run independently matched these counts. |
| Hosted PIT at dependency-refresh revision `fa9691f` | **Passed:** 1,191 / 1,396 detected (85.3%); 97 survived, 108 uncovered, and no timeout/runtime-error results. The existing 70% gate passed; the local run independently matched these counts. Later response-handling changes require a new hosted mutation result. |
| Fresh Maven Dependency-Check scan | **Passed:** Dependency-Check 13.0.0; 111 scanned records, 0 affected records, 0 advisory matches, 0 distinct IDs, and no suppressed findings. [Run 46509994293](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46509994293) and the linked verification record preserve the exact snapshot and scope. |
| Multipart fix and full Java verification | **Passed** at revision `37095ed`: 1,130 Surefire + 12 Failsafe = **1,142** executions; 0 failures/errors/skips. Six real HTTP regression cases cover the reproduced defect and JSON controls. Line and instruction counters remain unchanged; existing gates passed. |
| Rate-limit response ownership | **Passed:** both real HTTP cases fail against the original valve and pass with the corrected valve, including identity/gzip framing and retry metadata. |
| Forwarded SPA responses and security headers | **Passed:** original logger fails three of seven HTTP cases; the corrected logger passes all seven plus the existing logging/security tests and a response-commit regression. |
| Full local API fuzzer at revision `4183296` | **Passed:** 33 operations, all four phases, 4,580 generated cases, 67.71 seconds. Public/unauthenticated coverage limitations are preserved above. |
| Combined Java verification after the response fixes | **Passed** at Java revision `1724481`, JDK 21 / PostgreSQL 16.16: **1,135 Surefire + 21 Failsafe = 1,156** executions; 0 failures/errors/skips. Checkstyle and SpotBugs reported 0 violations/bugs/errors. Line coverage is 2,675/2,914 (91.8%); instruction coverage is 10,243/11,203, passing the unchanged 80% gate. PIT and Dependency-Check run separately as mandatory hosted steps. |
| Hosted follow-up at `254f61f` | [Java CI passed](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46522901393): both Ubuntu jobs matched the 1,156 local executions and line counts; both Windows jobs ran 879 executions and covered 2,172/2,914 lines (74.5%). Within each OS, testcase identities and per-class line counters matched across JDKs. PIT detected **1,195/1,400 mutations (85.4%)**, with 97 survivors and 108 uncovered. Dependency-Check again reported **0 matches among 111 records**, using the recorded NVD snapshot checked at 21:15:29 UTC. CodeQL and API fuzzing passed; ZAP API passed, while the baseline correctly blocked the CSP issues described above. |
| Combined verification with the strict CSP correction | **Passed** locally at `5ba8764`, JDK 21 / PostgreSQL 16.16: **1,138 Surefire + 22 Failsafe = 1,160** executions; 0 failures/errors/skips. Checkstyle and SpotBugs remain clean. Line coverage is 2,698/2,939 (91.8%); instruction coverage is 10,334/11,305, passing the unchanged gate. The contact frontend's 42 tests, production build, and complete npm audit passed. Hosted execution of the three packaged-browser cases was pending at this local checkpoint. |

At dependency-refresh revision `fa9691f`, the 17 additional Surefire executions relative to the actual baseline (1,130 versus 1,113) are 16 PostgreSQL-support validation cases and one Swagger UI asset regression case. At the later strict-CSP revision `5ba8764`, the runtime and CSP regressions bring the Surefire count to 1,138. The first integrated run had 13 support cases plus the Swagger case (1,127 Surefire executions); its failed database-isolation attempt is not counted as a successful full verification.

Reproduce the npm checks with `npm ci --ignore-scripts` followed by `npm audit --audit-level=low` in each frontend directory. Use the documented PostgreSQL service setup for the full Java checks. The completed updated dependency scan contains none of the original 197 matches. Application behavior and dynamic security checks remain separate gates; a clean dependency inventory does not substitute for those checks.

## Final PR verification and retained findings

[PR #43](https://github.com/jguida941/contact-suite-spring-react/pull/43) merged as [`b33e85b`](https://github.com/jguida941/contact-suite-spring-react/commit/b33e85b57ad1b3f7352e0d8d1ae2f9d31dee17a9). The verified PR head was `1728ac81272b1c423bdd5e1d5c07baad784ff4a2`; Java CI tested synthetic merge `917367b9226a947081ca55c7f6c68667bec4d3f0`. All three have tree `a6ba540ae7183c9e6bdccc8dd65bcfc15c62574b`. Artifact ZIP digests were checked against GitHub before reviewing the raw reports.

| Final check | Result and original evidence |
| --- | --- |
| [Java matrix](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46536782388) | Each Ubuntu JDK: **1,147 Surefire + 22 Failsafe = 1,169**, covering **2,700/2,941 lines (91.8%)**. Each Windows JDK: **891**, covering **2,195/2,941 (74.6%)**. Zero failures/errors/skips; testcase identities and per-class line counts match within each OS. |
| [Canonical quality reports](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46536782388/artifacts/15435407049) | PIT: **1,204/1,411 detected (85.3%)**, 99 survivors, 108 uncovered. Dependency-Check 13: **111 records, zero affected records, matches, distinct IDs, suppressed findings, or analysis errors**. NVD used the valid cached snapshot checked at 21:15:29 UTC; the report was generated at 23:41:33 UTC. |
| [Frontend and reporting jobs](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46536782388) | **44 frontend tests and 61 reporting/workflow tests passed**; both frontend builds and complete npm audits passed, with zero audit findings including development dependencies. |
| [Packaged Chromium report](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46536782500/artifacts/15433664073) | **3/3 passed in 7.96 seconds**, no skips/flaky results/retries: document/authentication controls, normal-user UI and Swagger, and rejection of direct and empty-style-to-untrusted-text injections. |
| [ZAP API raw reports](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46536782500/artifacts/15434926676) | Complete active/passive analysis: **0 FAIL / 3 WARN / 121 PASS rules**, **14,375 observed responses, zero HTTP 429**, and no rule 40018 or 10055 alerts. |
| [ZAP baseline raw reports](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46536782500/artifacts/15434707374) | **0 FAIL / 2 WARN / 68 PASS rules**, with no rule 10055 alerts. One baseline-only retry followed a Maven Central HTTP 429 that prevented the initial build; browser assertions and scanner rules were unchanged. |
| [API fuzzer raw reports](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46536782635/artifacts/15434616585) | **4,650 cases passed**, all 35 operations and four phases completed in **60.32 seconds**. Its public/unauthenticated limits remain: 30 operations returned only authentication denials, two encountered rate limiting, and 19 mostly rejected generated input. |

The standard API scan passed after deterministic validation was added, without disabling rule 40018 or changing the scanner policy. This verifies the revised build; it does not recover the missing earlier comparison bodies or prove every historical alert was a false positive.

The retained warnings describe distinct limitations:

- **Cookie 10010:** all five instances in each scan name `XSRF-TOKEN`, which the frontend reads for CSRF headers. Authentication, refresh, and fingerprint cookies separately use HttpOnly. This design does not protect against malicious JavaScript already executing in the same origin.
- **Isolation 90004:** missing COOP, COEP, and CORP headers are a real browser-isolation hardening gap retained as WARN, not evidence of a demonstrated authorization bypass. Each scan lists two COOP, two COEP, and five CORP instances.
- **Content type 100001:** the API scan's 13 instances are 11 HTML, one JavaScript, and one CSS response on SPA, Swagger, or static-asset paths; none is an `/api/` path. The baseline has no such alert.

Informational entries remain in the reports and were reviewed separately from packaged ZAP's non-informational FAIL policy. The sensitive-URL entry contains an **empty** `csrfToken` query parameter, not a token value; the application client calls the bare endpoint, and the report does not establish an application-generated leak. Base64 samples include a static JWT-header documentation example and masked CSRF material; document samples are consistent with the nonce generator, although the alert does not preserve their full response context. This review is bounded to the recorded samples, not a claim that every informational observation is harmless.

### Default-branch verification

The [default-branch Java run](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217362), [CodeQL run](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217360), [ZAP run](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217346), and [fuzzer run](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217441) verify merged application commit `b33e85b57ad1b3f7352e0d8d1ae2f9d31dee17a9` separately from the PR runs above.

The Java run completed successfully on its first attempt. Each Ubuntu JDK ran **1,147 Surefire + 22 Failsafe = 1,169 executions**, with **2,700/2,941 covered lines (91.8%)**; each Windows JDK ran **891 executions**, with **2,195/2,941 covered lines (74.6%)**. There were zero failures, errors, or skipped executions. Raw testcase identities and per-class line counters match between the two JDKs within each OS. The frontend builds, both complete npm audits, 44 application tests, 61 reporting tests, static analysis, and coverage gates passed.

The [canonical quality archive](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217362/artifacts/15438315933) records **1,204/1,411 detected mutations (85.3%)**, 99 survivors, and 108 uncovered mutations. Dependency-Check 13.0.0 records **111 scanned entries and zero affected entries, matches, distinct advisory IDs, suppressed findings, or analysis exceptions**. This default-branch run refreshed NVD: data was checked on November 30 at **7:18:00 p.m. Eastern** (`2026-12-01T00:18:00Z`), last modified at 7:17:15 p.m. Eastern, and the report was generated at `2026-12-01T00:18:17.409151223Z`. The earlier PR's cached snapshot remains separately identified above. Supplementary OSSIndex was unavailable without credentials, as already disclosed.

The [canonical job log](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217362/job/142273197711) explains the longer dependency stage: its cache lookup missed, so NVD initialized **435,363 records** in **1,166,877 ms (about 19 minutes 27 seconds)**. Dependency analysis then took 10 seconds. The run completed without logged update errors or retries and saved the fresh advisory cache. This initialization time is separate from test execution and scan analysis time.

All **12 executed checks on the merged application succeeded**. The three additional jobs were planned skips for published-release packaging and the two opt-in full-validation container checks. The [badge publication job](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217362/job/142290192928) verified that the tested application revision was still the branch head, then published [`49402a9`](https://github.com/jguida941/contact-suite-spring-react/commit/49402a9cb6b85da4a71863f37a7f1fee45ffd357), whose sole parent is `b33e85b`. It changes only `badges/dependency.json`, `badges/mutation.json`, and `badges/spotbugs.json`. All four published badge files, including the unchanged JaCoCo file, exactly match the canonical archive: **0 dependency matches, 85.3% mutation detection, 91.8% line coverage, and 0 SpotBugs findings**. The tested application commit and later badge-only commit are distinct.

The fresh default-branch Chromium suite passed all three cases in **5.205 seconds**, with no failures, skips, flaky results, or retries. Baseline ZAP completed with **0 non-informational FAIL / 2 WARN / 68 PASS**; API ZAP completed with **0 non-informational FAIL / 3 WARN / 121 PASS**, **14,386 measured responses and zero HTTP 429s**, and no rule 40018 or 10055 alert. The fuzzer passed **4,685 generated cases** across all 35 operations and four phases in **41.406 seconds**. These default-branch security jobs needed no retry. Their retained warnings and public/unauthenticated scope limits match the review above.

The [browser](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217346/artifacts/15436545011), [baseline](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217346/artifacts/15435322895), [API](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217346/artifacts/15436320753), and [fuzzer](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217441/artifacts/15435512461) archive digests all matched GitHub's SHA256 metadata. This documentation-only follow-up changes no application code, dependency, workflow, scanner rule, or published badge value.

### Verified archive identities

All nine Java and badge archives and all four dynamic-check archives were reconciled with fresh GitHub metadata and their original ZIP bytes. Each archive is bound to application commit `b33e85b57ad1b3f7352e0d8d1ae2f9d31dee17a9`. The hashes below identify those exact archives; downloads remain subject to the workflows' artifact retention.

| Archive | GitHub artifact ID | ZIP SHA256 |
| --- | ---: | --- |
| [api-fuzzing-results](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217441/artifacts/15435512461) | 15435512461 | `1e40ec808686759f995728ee2f8edf2641feb17c144888305e05f92179faa1bb` |
| [canonical-qa-badges](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217362/artifacts/15437861618) | 15437861618 | `7eff17e549d61388a9b04badf491feebfb88720d387ed4d440ab16536ea73ee7` |
| [csp-browser-report](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217346/artifacts/15436545011) | 15436545011 | `e6c45ea4caab0728e859f8e30ae35a4b472c35e4bf816385257f457b5d01e0a0` |
| [quality-reports-Linux-jdk17](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217362/artifacts/15435786601) | 15435786601 | `8087eff5a23877ed42f593da946ebbe60370cf2c76e78f99a6a9d2397c6e824e` |
| [quality-reports-Linux-jdk21](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217362/artifacts/15438315933) | 15438315933 | `427eb2290532e40e65651605bc843355fe7ec16de42179a0abeff2a6f91bfead` |
| [quality-reports-Windows-jdk17](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217362/artifacts/15434569630) | 15434569630 | `5fbab603454d2e12ce3eefa8497e050e135127fb28969ba8380061298868e06c` |
| [quality-reports-Windows-jdk21](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217362/artifacts/15435911504) | 15435911504 | `83af0deeb1c8c96a9a678d1a611fbe129c6f78bf9cee99fac7b87fd8dac22003` |
| [test-reports-Linux-jdk17](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217362/artifacts/15436230889) | 15436230889 | `52e90cd054f36c2bccb74b62673e4a182383176cd61674f4045889afa46acc4a` |
| [test-reports-Linux-jdk21](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217362/artifacts/15437174200) | 15437174200 | `aa0a41df87f001246936d3d5d79c16a586376e43e3f4389bb44e7dafbab97cea` |
| [test-reports-Windows-jdk17](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217362/artifacts/15434324820) | 15434324820 | `779ea6d2485d0435c058f73cec821714925f6016d3a5efa9a025d552ddea0e57` |
| [test-reports-Windows-jdk21](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217362/artifacts/15434768855) | 15434768855 | `de9e2e623629e467ef6e612ed0b717dac8890003d5bf6f707d53a2e8aee3a359` |
| [zap-api-report](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217346/artifacts/15436320753) | 15436320753 | `98faeee281f1994dfb8a1fe7b2a0a80a34c4424c3fbf348c3d1bb0a3ddb9d95e` |
| [zap-baseline-internal](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217346/artifacts/15435322895) | 15435322895 | `491ed3a5bbd7e2bc9fedebca26ab7125a28622b104f929993add9e6f7ff9411a` |
