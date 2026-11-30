# Quality gates and reports

Use the [Java CI workflow](https://github.com/jguida941/contact-suite-spring-react/actions/workflows/java-ci.yml) for current results. The [QA summary](#qa-summary) explains the current metrics. Screenshots are historical illustrations, not current evidence. [Pipeline jobs and runners](pipeline.md).

[![CodeQL](https://img.shields.io/github/actions/workflow/status/jguida941/contact-suite-spring-react/codeql.yml?branch=master&label=CodeQL&logo=github&logoColor=white)](https://github.com/jguida941/contact-suite-spring-react/actions/workflows/codeql.yml)

[![JaCoCo](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/jguida941/contact-suite-spring-react/master/badges/jacoco.json)](#qa-summary)
[![PITest](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/jguida941/contact-suite-spring-react/master/badges/mutation.json)](#qa-summary)
[![SpotBugs](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/jguida941/contact-suite-spring-react/master/badges/spotbugs.json)](#static-analysis--quality-gates)
[![OWASP Dependency-Check](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/jguida941/contact-suite-spring-react/master/badges/dependency.json)](#static-analysis--quality-gates)

## Testing Philosophy & Strategy (ADR-0031, ADR-0048)

### Explicit PostgreSQL service and JVM isolation

The test harness connects to an explicitly provisioned PostgreSQL service through `TEST_POSTGRES_URL`, `TEST_POSTGRES_USER`, and `TEST_POSTGRES_PASSWORD`. GitHub Actions owns the Ubuntu job's disposable service; local developers own the service they start. Java tests do not launch Docker or choose an implicit database. Missing connection configuration makes the full database suite fail instead of silently substituting H2.

`PostgresTestSupport` creates one distinct database per JVM inside the supplied disposable PostgreSQL service. Surefire, Failsafe, and PIT can keep their databases alive for their full process lifetimes without sharing mutable fixtures or database-wide migration metadata. The supplied connection identifies a dedicated control database and requires a login with CREATEDB privileges. Java does not drop databases; CI removes the complete service at job completion, and local cleanup removes only the dedicated container created for that test run.

This replaces the earlier Java Testcontainers setup described in ADR-0048. The PostgreSQL-backed tests remain in the full suite, and coverage and mutation thresholds are unchanged. See [local commands and ownership](../operations/postgresql-tests.md).

## Static Analysis & Quality Gates

| Layer               | Tool                       | Focus                                                                                |
|---------------------|----------------------------|--------------------------------------------------------------------------------------|
| Coverage            | **JaCoCo**                 | Line coverage reporting and separate instruction-coverage gates during `mvn verify`.                                |
| Mutation            | **PITest**                 | Ensures assertions catch injected faults; threshold currently 70%.                   |
| Style & complexity  | **Checkstyle**             | Formatting, naming, indentation, import ordering, and boolean simplification.        |
| Bug patterns        | **SpotBugs**               | Bytecode bug-pattern scanning via `spotbugs-maven-plugin` (fails build on findings). |
| Dependency security | **OWASP Dependency-Check** | CVE scanning backed by `NVD_API_KEY`; scanner errors and high/critical findings fail validation.                    |
| Semantic security   | **CodeQL**                 | Detects SQLi/XSS/path-traversal patterns in a separate workflow.                     |

Each required layer has a named CI step. Mutation and Maven dependency scanning run once on Ubuntu / JDK 21; compatibility tests run across the matrix. Both frontend lockfiles are audited separately, including development dependencies. Dependabot supplies scheduled dependency-update PRs; see [its configuration](../../.github/dependabot.yml).

## Mutation Testing & Quality Gates

**Why mutation testing matters**: Line coverage (JaCoCo) shows what code executes, not whether tests catch bugs. A test that runs code but never asserts anything still counts as "covered". Mutation testing checks whether tests detect selected injected faults. Equivalent mutations and untested fault classes limit what any score establishes.

**Enforcement**: PIT's configured threshold is 70%. CI runs it once on Ubuntu / JDK 21 against the configured `contactapp.*` classes and `contactapp.*Test` tests. The other matrix jobs explicitly report the check as skipped and name the authoritative job. Running it on every OS is not required to establish this shared mutation result.

The mutation report distinguishes **killed**, **survived**, **not covered**, and other PIT statuses. A detected mutation is not necessarily a killed mutation: tool-reported detection can include timeouts. The displayed score is detected mutations divided by all generated mutations, matching PIT's detection semantics. See the status breakdown before interpreting a high score as assertion quality.

A failed mutation command stays failed. CI never retries with PIT disabled, and a missing report after a successful command is a reporting error. [Pipeline scopes and failure rules](pipeline.md#failure-and-skip-behavior).

## Test layers

Static analysis checks source and bytecode patterns; unit and service tests exercise behavior; integration tests exercise the application and database boundary. Mutation testing challenges the assertions in the selected tests. Each layer contributes different evidence.

## Checkstyle Rule Set
| Check Group                                                                                                          | Focus                                                                              |
|----------------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------|
| `ImportOrder`, `AvoidStarImport`, `RedundantImport`                                                                  | Enforce ordered/separated imports, no wildcards, and no duplicates.                |
| `NeedBraces`, `LeftCurly`, `RightCurly`, `EmptyBlock`                                                                | Require braces and consistent brace placement; flag empty blocks.                  |
| `WhitespaceAround`, `WhitespaceAfter`, `NoWhitespaceBefore`, `NoWhitespaceAfter`, `SingleSpaceSeparator`, `ParenPad` | Enforce consistent spacing around tokens and parentheses.                          |
| `Indentation`, `LineLength`, `FileTabCharacter`, `NewlineAtEndOfFile`                                                | Align indentation, cap lines at 120 chars, disallow tabs, ensure trailing newline. |
| `ModifierOrder`, `RedundantModifier`                                                                                 | Keep modifier order canonical and drop redundant keywords.                         |
| `MethodLength`, `MethodParamPad`, `MethodName`, `ParameterName`, `LocalVariableName`, `MemberName`                   | Bound method size and enforce naming/padding conventions.                          |
| `HiddenField`                                                                                                        | Prevent locals/parameters from shadowing fields (except constructors/setters).     |
| `MagicNumber`                                                                                                        | Flags unwanted literals (excluding -1, 0, 1) to encourage constants.               |
| `SimplifyBooleanExpression`, `SimplifyBooleanReturn`, `OneStatementPerLine`                                          | Reduce complex boolean logic and keep one statement per line.                      |
| `FinalParameters`, `FinalLocalVariable`                                                                              | Encourage immutability for parameters and locals when possible.                    |


## SpotBugs
<img width="1037" height="767" alt="SpotBugs Analysis Report" src="https://github.com/user-attachments/assets/419bd8e1-9974-4db2-ad3a-0f83a9c014db" />


## SpotBugs Commands
```bash
# Run SpotBugs as part of the normal build
mvn -Ddependency.check.skip=true verify

# Fail fast on SpotBugs findings during local iterations
mvn spotbugs:check

# Generate the HTML report at target/spotbugs.html
mvn spotbugs:spotbugs

# Open the SpotBugs GUI to inspect findings interactively
mvn spotbugs:gui
```
> CI already runs SpotBugs inside `mvn verify`; these commands help when iterating locally.

## Dependency security reports

OWASP Dependency-Check identifies potential matches between the resolved Maven artifacts and published advisories. The canonical job scans the same dependency tree once, including test dependencies. Any scanner error is a failed validation, not a clean result. `NVD_API_KEY` is supplied through the environment. Optional analyzers must be configured deliberately; unavailable services must not be hidden by accepting all scanner errors.

These counts have different units:

| Metric | What it counts |
| --- | --- |
| Dependencies scanned | Dependency artifact records in the scan |
| Affected dependencies | Scanned artifact records with at least one unsuppressed finding |
| Unique advisories | Distinct advisory identifiers across the scan |
| Findings | Dependency/advisory pairs; the same advisory can affect several artifacts |
| Severity breakdown | The severity of each finding, using the same occurrence basis as the finding total |

For example, **17 affected dependencies out of 127 scanned, with 197 findings** is possible: a single dependency can have several advisories, and an advisory can occur on several dependency artifacts. “197 vulnerabilities out of 127 scanned” compares different units and is not a valid percentage. Read the unique-advisory total separately. Findings are scanner matches requiring package/version analysis; the count alone does not establish exploitability in this application.

The npm audits cover both frontends' locked production and development dependencies. A clean Maven scan does not imply clean npm dependencies, and the reverse is also true.

## QA summary

Each matrix job emits measured test counts, line coverage, mutation status, and dependency-scan status. The summary carries the revision, platform/JDK, test scope, command outcomes, and definite reasons for checks that did not run. The downloadable dashboard consumes the same report data. It does not invent a trend or substitute sample results when a report is missing.

**Tests:** Surefire and Failsafe `<testcase>` execution records are counted separately and then combined, including nested test cases. Suite-level `tests` attributes are not the execution source of truth: a report can contain real cases even when its suite attribute says zero. Runtime is the summed test-report duration, not the wall-clock CI duration. Framework-skipped cases are distinguished from test suites excluded by the selected Maven profile.

**Coverage:** The line percentage is covered production lines divided by covered plus missed production lines from JaCoCo's top-level `LINE` counter. It is not determined by test count. Ubuntu includes the explicit PostgreSQL service and integration suites; Windows uses the smaller H2 scope. Older summaries also undercounted nested test cases, so screenshot totals are not authoritative execution counts. Compare identical revisions and scopes before treating a percentage difference as a regression. The Maven gate uses instruction coverage rather than the displayed line metric; see [the exact scopes and thresholds](pipeline.md#test-and-coverage-scopes).

**Check states:** Passed, failed, skipped, cancelled, and reporting-error states are distinct. A skipped check has a reason. A failed check may still expose useful report counts, but those counts do not turn the check green. An expected but absent report is never presented as “likely skipped” or as zero vulnerabilities.

**Historical screenshots:** The images below show older reports and may use superseded terminology or counts. Use the linked workflow run and its artifacts for current results. Documentation does not claim historical coverage, test counts, or scan results are current.

## GitHub Actions QA Metrics Table

<img width="1271" height="970" alt="GitHub Actions QA Metrics Dashboard" src="https://github.com/user-attachments/assets/69495c27-8e44-4383-8a41-192543384526" />

## QA Console React Dashboard

Need richer visuals?<br>
Download the `quality-reports-<os>-jdk<ver>` artifact from the workflow run, unzip it, and from the artifact root run:

```bash
cd ~/Downloads/quality-reports-<os>-jdk<ver>
python site/serve_quality_dashboard.py --path site
```

(If the artifact retains the `target/site` structure, run `python target/site/serve_quality_dashboard.py --path target/site`.) <br>
Modern browsers block ES modules when loaded directly from `file://` URLs <br>
The helper binds only to `127.0.0.1`, opens `http://127.0.0.1:<port>/site/qa-dashboard/index.html`, and serves the common artifact root. This keeps `metrics.json`, JaCoCo, and the sibling PIT, SpotBugs, and Dependency-Check reports reachable through their existing links. <br>
You’ll see the same KPIs, inline progress bars, and quick links over to the JaCoCo, SpotBugs, Dependency-Check, and PITest HTML reports, all sourced from the exact results of that build.

<img width="1029" height="769" alt="QA Console React Dashboard" src="https://github.com/user-attachments/assets/d1fc1a3e-844d-4a7a-9e84-d78abcb248f3" />


## CodeCov Coverage Sunburst

<table>
  <tr>
    <td width="300" valign="middle">
      <a href="https://app.codecov.io/gh/jguida941/contact-suite-spring-react">
        <img
          src="https://codecov.io/gh/jguida941/contact-suite-spring-react/graphs/sunburst.svg"
          alt="Codecov coverage sunburst"
        />
      </a>
    </td>
    <td valign="middle">
      The sunburst shows which packages and classes are covered by tests.<br/>
      <a href="https://app.codecov.io/gh/jguida941/contact-suite-spring-react">
        Open the full-screen interactive sunburst on Codecov »
      </a>
    </td>
  </tr>
</table>
