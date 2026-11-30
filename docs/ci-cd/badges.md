# QA badge generation and publication

The README's Shields badges render the JSON files committed under `badges/`. They represent the last published canonical QA result, not a fresh scan performed when someone opens the README. Use the [Java CI run and its artifacts](https://github.com/jguida941/contact-suite-spring-react/actions/workflows/java-ci.yml) to verify the tested revision and each check's outcome.

## Metrics and units

| File | Badge value after a successful check | Meaning |
| --- | --- | --- |
| `badges/jacoco.json` | Line coverage percentage | Covered production lines divided by covered plus missed lines. The Maven instruction-coverage gate is a separate measurement. |
| `badges/mutation.json` | PIT detection percentage | Detected mutations divided by generated mutations. Detection can include statuses other than killed; the full report preserves the breakdown. |
| `badges/spotbugs.json` | `N findings` | SpotBugs findings in the report. |
| `badges/dependency.json` | `N matches` | Dependency/advisory pairs, not distinct advisory identifiers or affected dependency records. |

One dependency can match several advisories, and one advisory can affect several dependencies. The job summary and dashboard report affected records, scanned records, distinct advisory IDs, and matches separately. A badge alone cannot express all four counts. See [the report definitions](quality-reports.md#dependency-security-reports).

Older committed badges may still use the former `vulns` or `clean` wording until the next verified publication. Their values are historical results; changing the label or upgrading a dependency does not establish a new scan result.

## Publication rules

[`scripts/ci_metrics_summary.py`](../../scripts/ci_metrics_summary.py) combines report contents with the actual workflow step outcomes. The canonical Ubuntu / JDK 21 job generates badge candidates with `UPDATE_BADGES=true`. It stages them only after that job's required checks and summary succeed.

The separate `publish-badges` job waits for all four compatibility jobs, both frontend audits and builds, and the reporting regression tests. It publishes only on a successful `main` or `master` push, and only if the tested revision is still the branch head. Pull requests and manual runs retain their reports without publishing repository badges. A failed gate, unavailable required security credential, or missing expected report blocks publication; the previous published badges remain visible.

These protections are defined in the [workflow](../../.github/workflows/java-ci.yml) and [pipeline documentation](pipeline.md#failure-and-skip-behavior). Local generation alone does not satisfy them.

## States and colors

Numeric badges require both a successful owning step and a valid report. A failed step remains failed even if it produced useful counts. An intentionally unscheduled check requires an explicit reason; a missing report after claimed success is a report error.

| Observation | Generated candidate badge |
| --- | --- |
| Successful coverage or mutation check | Percentage; green at 90% or above, yellow below 90% |
| Successful SpotBugs check | `N findings`; green for zero, red for a positive count |
| Successful dependency check | `N matches`; green for zero, red for a positive count |
| Failed step or report error | Explicit state in red, without a success percentage or zero finding count |
| Skipped, cancelled, unavailable, or report available without a recorded outcome | Explicit state in gray |

Badge colors do not define gate thresholds. In particular, the dependency gate's CVSS threshold and the coverage gate's instruction counter are configured separately in `pom.xml`. The detailed summary contains the state reasons and evidence needed to interpret the badge.

## Local inspection and configuration

After running the relevant checks, inspect their reports with:

```bash
python scripts/ci_metrics_summary.py
```

The helper reads the existing `target/` reports; it does not execute tests or scanners. Without recorded command outcomes, valid reports are labeled **Report available**, not **Passed**. Do not fabricate success outcomes to turn a local report into a verified badge.

The workflow records `BUILD_OUTCOME`, `MUTATION_OUTCOME`, and `DEPENDENCY_OUTCOME`, plus reasons for skipped checks and the test scope. `UPDATE_BADGES` is disabled by default. For a local generation experiment, `BADGE_OUTPUT_DIR` can point to a separate directory such as `target/badge-preview`; generated candidates should be reviewed together with their summary. The normal repository publication path is the gated CI job above.
