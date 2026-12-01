# November 2026 security and CI maintenance

**November 30, 2026 — completed and merged.**

Contact Suite began as a CS320 coursework project in 2025 and was maintained in January 2026. This update revisits the application after subsequent dependency releases and security advisories. It also corrects several problems with the CI pipeline and the way it reported test results.

[PR #43](https://github.com/jguida941/contact-suite-spring-react/pull/43) was merged into `master` after all required checks passed. The merged application passed a separate round of verification on the default branch, and its quality badges were updated automatically.

## Dependency updates

The original November scan found 197 advisory matches across 17 affected dependency records. That does not mean there were 197 independently exploitable vulnerabilities: a single dependency can match multiple advisories, and an advisory can affect more than one record.

| Measurement | Before | After |
| --- | ---: | ---: |
| Java dependency records scanned | 127 | 111 |
| Affected Java dependency records | 17 | 0 |
| Java advisory matches | 197 | 0 |
| Distinct Java advisory IDs | 145 | 0 |
| Contact app npm packages flagged | 22 | 0 |
| QA dashboard npm packages flagged | 16 | 0 |

Spring Boot, Spring Security, Jackson, Tomcat, PostgreSQL JDBC, Swagger UI, and the frontend dependency trees were updated. The vulnerable Docker-client transport bundled with Testcontainers was removed; real PostgreSQL integration tests now use a disposable database service, with a separate database for each test JVM.

The npm audits include development dependencies. The final Java scan used refreshed NVD data and completed without suppressions or reported analysis errors. RetireJS also completed; the optional OSSIndex analyzer was unavailable without credentials. These results describe the dependencies and advisory sources examined, not a guarantee that the entire application is vulnerability-free.

The [original scan inventory](dependency-baseline-2026-11-30.json) and [updated inventory](dependency-verification-2026-11-30.json) preserve the component-level results. The [dependency change history](2026-11-coursework-evidence.md#changes-to-the-17-originally-affected-records) lists all 17 originally affected records and their replacements. No comparable clean scan from 2025 survives, so this report does not claim that the original coursework was free of known vulnerabilities.

## CI and reporting improvements

The previous pipeline could retry failed checks with mutation testing and security scanning disabled. That fallback has been removed. A missing or incomplete report now prevents a successful result rather than being presented as a pass.

The summary counts individual test executions, including nested Surefire tests and Failsafe integration tests. Coverage and mutation bars, status icons, and severity indicators are retained, with clearer explanations beneath the results. The QA dashboard no longer substitutes demonstration data for missing evidence.

Ubuntu runs the full PostgreSQL suite; Windows runs a smaller H2-compatible suite. Both are tested on Java 17 and 21. The difference in line coverage reflects those test scopes, not a difference between Java versions.

PIT and OWASP Dependency-Check run once on Ubuntu with Java 21. Other matrix jobs explain why they skip those steps. The existing coverage, mutation, and security thresholds remain unchanged. Standalone Claude review is now manual, and release packaging and optional container checks run only for their designated events.

See the [CI pipeline](../ci-cd/pipeline.md) and [quality report definitions](../ci-cd/quality-reports.md) for the ongoing workflow.

## Application fixes

The security checks also uncovered problems in the application itself. Regression tests were added for the behavior corrected during this review.

| Problem | Correction |
| --- | --- |
| Malformed multipart requests returned HTTP 500 on JSON endpoints | Return HTTP 415 for unsupported request types. |
| The Tomcat error handler could corrupt rate-limit responses | Preserve application-owned response bodies, compression and retry headers. |
| Request logging could leave forwarded pages empty and without security headers | Remove unnecessary response wrappers while retaining logging and redaction. |
| The frontend's Content Security Policy conflicted with legitimate UI styles and validation | Use a single strict header policy, fresh document nonces, exact vendor-style hashes and Zod's supported non-JIT mode. |
| PostgreSQL rejected usernames containing NUL characters | Reject that unsupported character during input validation while retaining Unicode and apostrophes. |
| Identical validation failures could return different public error messages | Select validation messages deterministically without changing the response schema or constraints. |

The duplicate-key messages seen in PostgreSQL logs came from negative tests that intentionally create duplicate IDs and expect HTTP 409. Those tests passed; the messages were not evidence of database collisions between workers.

The API fuzzer and ZAP checks were also corrected to require completed scans. The fuzzer's timeout was corrected from 10,000 seconds to 10 seconds. Earlier ZAP registration alerts remain documented; the final scan passed with the same blocking rules enabled. The earlier alerts cannot be conclusively classified from the retained comparison data.

## Final verification

The following results come from the successful default-branch verification of application commit [`b33e85b`](https://github.com/jguida941/contact-suite-spring-react/commit/b33e85b57ad1b3f7352e0d8d1ae2f9d31dee17a9), not a combination of results from different revisions.

| Check | Result |
| --- | --- |
| Ubuntu, Java 17 and 21 | 1,169 test executions per job; 91.8% line coverage |
| Windows, Java 17 and 21 | 891 test executions per job; 74.6% line coverage |
| Java test failures, errors or skipped executions | 0 |
| PIT mutation detection | 85.3% (1,204 of 1,411 mutations) |
| OWASP Dependency-Check | 0 matches across 111 scanned records |
| SpotBugs | 0 findings |
| Frontend and reporting | 44 application tests and 61 reporting tests passed; both builds and npm audits passed |
| CodeQL | Passed |
| Packaged Chromium | 3 of 3 browser tests passed |
| API fuzzing | 4,685 generated cases passed across 35 operations |
| ZAP baseline | 0 blocking findings; 2 warning rules |
| ZAP API | 0 blocking findings; 3 warning rules; 14,386 responses, no HTTP 429 |

All 12 executed checks passed. The release-packaging and two optional container jobs were intentionally skipped. The displayed line coverage is distinct from the instruction coverage used by the Maven quality gates, which also passed.

The default-branch dependency scan took longer because its advisory cache was missing. After downloading and initializing the fresh NVD database, the dependency analysis itself took 10 seconds. The cache was saved for subsequent runs.

The verified badges were published in [`49402a9`](https://github.com/jguida941/contact-suite-spring-react/commit/49402a9cb6b85da4a71863f37a7f1fee45ffd357), a separate commit that only updates badge files.

## Remaining limitations

The ZAP warnings concern the frontend-readable CSRF cookie, missing cross-origin isolation headers, and non-API content encountered by the API scanner. The cookie is intentionally readable by the frontend for CSRF protection; authentication cookies use HttpOnly. The missing isolation headers remain a hardening opportunity.

The automated dynamic scans primarily exercise public, unauthenticated endpoints. The packaged browser tests cover normal-user and Swagger flows, but not the entire admin dashboard or every authenticated operation. Production rate limits were retained; only the disposable ZAP API fixture used increased limits to avoid interrupting the scan.

The maintenance work is complete for the stated scope. The remaining warnings and coverage limits are recorded rather than treated as resolved vulnerabilities.

## Supporting records

- [Detailed technical evidence and historical checkpoints](2026-11-coursework-evidence.md)
- [Merged pull request and verification history](https://github.com/jguida941/contact-suite-spring-react/pull/43)
- [Default-branch Java CI and badges](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217362)
- [CodeQL](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217360), [browser and ZAP](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217346), and [API fuzzing](https://github.com/jguida941/contact-suite-spring-react/actions/runs/46539217441)
