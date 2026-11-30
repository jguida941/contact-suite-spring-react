#!/usr/bin/env python3
"""Render observed QA results together with explicit GitHub Actions outcomes.

A missing or invalid report cannot establish success. A skipped check needs an
explicit workflow reason; report presence never overrides a failed gate.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "target"
BADGES_DIR = ROOT / "badges"
SEVERITY_ORDER = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"]
STATUS_LABELS = {
    "passed": "Passed", "failed": "Failed", "skipped": "Skipped",
    "cancelled": "Cancelled", "error": "Report error", "reported": "Report available",
    "unavailable": "Unavailable",
}
STATUS_ICONS = {
    "passed": "✅", "failed": "❌", "skipped": "🟡", "cancelled": "⏹️",
    "error": "❌", "reported": "ℹ️", "unavailable": "⚪",
}
SEVERITY_ICONS = {"CRITICAL": "🟥", "HIGH": "🟧", "MEDIUM": "🟨", "LOW": "🟩", "UNKNOWN": "⬜"}


class ReportError(ValueError):
    """A report exists but cannot support the advertised measurement."""


def percent(part: float, whole: float) -> float:
    return round(part / whole * 100, 1) if whole else 0.0


def _xml(path: Path, expected_root: str | None = None) -> ET.Element:
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as exc:
        raise ReportError(f"Cannot read {path.name}: {exc}") from exc
    if expected_root and root.tag != expected_root:
        raise ReportError(f"{path.name}: expected {expected_root} root, found {root.tag}")
    return root


def _count(value: Any, label: str) -> int:
    try:
        result = int(value)
    except (ValueError, TypeError) as exc:
        raise ReportError(f"Invalid count for {label}") from exc
    if result < 0 or str(result) != str(value):
        raise ReportError(f"Invalid count for {label}: {value}")
    return result


def load_jacoco() -> dict[str, Any] | None:
    path = TARGET / "site" / "jacoco" / "jacoco.xml"
    if not path.exists():
        return None
    root = _xml(path, "report")
    counters = root.findall("./counter[@type='LINE']")
    if len(counters) != 1:
        raise ReportError("JaCoCo must contain exactly one report-level LINE counter")
    covered = _count(counters[0].get("covered"), "covered lines")
    missed = _count(counters[0].get("missed"), "missed lines")
    total = covered + missed
    if total == 0:
        raise ReportError("JaCoCo reports no executable lines")
    return {"covered": covered, "missed": missed, "total": total, "pct": percent(covered, total)}


def load_pitest() -> dict[str, Any] | None:
    path = TARGET / "pit-reports" / "mutations.xml"
    if not path.exists():
        return None
    mutations = list(_xml(path, "mutations").iter("mutation"))
    if not mutations:
        raise ReportError("PIT report contains no mutations")
    statuses: Counter[str] = Counter()
    detected = 0
    for mutation in mutations:
        status = mutation.get("status")
        flag = mutation.get("detected")
        if not status or flag not in {"true", "false"}:
            raise ReportError("PIT mutation is missing its status or detected flag")
        statuses[status] += 1
        detected += flag == "true"
    return {
        "total": len(mutations), "killed": statuses["KILLED"],
        "survived": statuses["SURVIVED"], "no_coverage": statuses["NO_COVERAGE"],
        "detected": detected, "pct": percent(detected, len(mutations)),
        "statuses": dict(sorted(statuses.items())),
    }


def load_dependency_check() -> dict[str, Any] | None:
    path = TARGET / "dependency-check-report.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise ReportError(f"Cannot read {path.name}: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("dependencies"), list):
        raise ReportError("Dependency-Check report must contain a dependencies array")
    scan_info = data.get("scanInfo", {})
    if not isinstance(scan_info, dict):
        raise ReportError("Dependency-Check scanInfo must be an object")
    # A partial analyzer result cannot certify a completed scan.
    if scan_info.get("analysisExceptions"):
        raise ReportError("Dependency-Check reports analysis exceptions; scan is incomplete")
    dependencies = data["dependencies"]
    if not dependencies:
        raise ReportError("Dependency-Check scanned no dependency records")
    unique: set[str] = set()
    severity_counts: Counter[str] = Counter()
    affected = findings = 0
    for dependency in dependencies:
        if not isinstance(dependency, dict):
            raise ReportError("Dependency-Check dependency must be an object")
        vulns = dependency.get("vulnerabilities", [])
        if not isinstance(vulns, list):
            raise ReportError("Dependency-Check vulnerabilities must be an array")
        # Count each dependency/advisory pair once, even if a source repeats it.
        by_id: dict[str, str] = {}
        for vuln in vulns:
            if not isinstance(vuln, dict) or not isinstance(vuln.get("name"), str) or not vuln["name"].strip():
                raise ReportError("Dependency-Check finding is missing its advisory ID")
            advisory = str(vuln["name"]).strip().upper()
            severity = str(vuln.get("severity") or "UNKNOWN").upper()
            if severity not in SEVERITY_ORDER:
                severity = "UNKNOWN"
            prior = by_id.get(advisory, "UNKNOWN")
            by_id[advisory] = min(prior, severity, key=SEVERITY_ORDER.index)
        if by_id:
            affected += 1
        findings += len(by_id)
        unique.update(by_id)
        severity_counts.update(by_id.values())
    return {
        "dependencies": len(dependencies), "vulnerable_dependencies": affected,
        "vulnerabilities": findings, "unique_advisories": len(unique),
        "severity": {level: severity_counts[level] for level in SEVERITY_ORDER},
        "engine_version": scan_info.get("engineVersion"),
        "data_sources": scan_info.get("dataSource", []),
    }


def _test_reports(directory: Path) -> dict[str, Any] | None:
    paths = sorted(directory.glob("TEST-*.xml"))
    if not paths:
        return None
    result = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0, "time": 0.0}
    names: set[str] = set()
    for path in paths:
        root = _xml(path)
        if root.tag not in {"testsuite", "testsuites"}:
            raise ReportError(f"{path.name}: expected a JUnit test suite")
        suites = list(root.iter("testsuite"))
        if not suites:
            raise ReportError(f"{path.name}: no test suites found")
        parents = {child: parent for parent in root.iter() for child in parent}
        executions: dict[ET.Element, dict[str, int]] = {}
        for case in root.iter("testcase"):
            if parents[case].tag != "testsuite":
                raise ReportError(f"{path.name}: testcase is not a direct child of a test suite")
            identity = (case.get("classname", ""), case.get("name", ""))
            if not all(part.strip() for part in identity):
                raise ReportError(f"{path.name}: testcase is missing its class or name")
            outcomes = {child.tag for child in case} & {"failure", "error", "skipped"}
            if len(outcomes) > 1:
                raise ReportError(f"{path.name}: conflicting testcase outcomes for {identity}")
            executions[case] = {
                "tests": 1, "failures": int("failure" in outcomes),
                "errors": int("error" in outcomes), "skipped": int("skipped" in outcomes),
            }
        if not executions:
            raise ReportError(f"{path.name}: no testcase execution records found")

        for suite in suites:
            name = suite.get("name", "").strip()
            if not name:
                raise ReportError(f"{path.name}: test suite is missing its name")
            if name in names:
                raise ReportError(f"Duplicate test suite {name} in {directory.name}")
            names.add(name)
            counts = {key: _count(suite.get(key), f"{name} {key}")
                      for key in ("tests", "failures", "errors", "skipped")}
            if counts["failures"] + counts["errors"] + counts["skipped"] > counts["tests"]:
                raise ReportError(f"{name}: outcome counts exceed test count")
            # Surefire can put nested-class records in their outer class's XML
            # while the suite counters describe only that outer class (even 0).
            # Accept either counter scope, but always count execution records.
            descendants = list(suite.iter("testcase"))
            own = [case for case in suite.findall("testcase") if case.get("classname") == name]
            observed = [{key: sum(executions[case][key] for case in cases) for key in counts}
                        for cases in (descendants, own)]
            if counts not in observed:
                raise ReportError(f"{name}: suite counts conflict with testcase execution records")
            try:
                duration = float(suite.attrib["time"])
            except (ValueError, KeyError) as exc:
                raise ReportError(f"{name}: invalid suite duration") from exc
            if not 0 <= duration < float("inf"):
                raise ReportError(f"{name}: invalid suite duration")
            # Keep outer report durations; do not add nested aggregates again.
            parent = parents.get(suite)
            while parent is not None and parent.tag != "testsuite":
                parent = parents.get(parent)
            if parent is None:
                result["time"] += duration
        # Each XML testcase node contributes once, regardless of wrappers.
        for counts in executions.values():
            for key, count in counts.items():
                result[key] += count
    result["time"] = round(result["time"], 2)
    result["executed"] = result["tests"] - result["skipped"]
    return result


def load_surefire() -> dict[str, Any] | None:
    """Combine Surefire and Failsafe; never count failsafe-summary.xml twice."""
    unit = _test_reports(TARGET / "surefire-reports")
    integration = _test_reports(TARGET / "failsafe-reports")
    if os.environ.get("INTEGRATION_EXPECTED", "").lower() == "true" and integration is None:
        raise ReportError("Failsafe integration reports are required for this job but missing")
    if unit is None:
        return None
    result = dict(unit)
    for key in ("tests", "failures", "errors", "skipped", "time", "executed"):
        result[key] += (integration or {}).get(key, 0)
    result["time"] = round(result["time"], 2)
    result["surefire"] = unit
    result["failsafe"] = integration
    return result


def load_spotbugs_count() -> int | None:
    for name in ("spotbugsXml.xml", "spotbugs.xml"):
        path = TARGET / name
        if path.exists():
            return len(list(_xml(path, "BugCollection").iter("BugInstance")))
    return None


@dataclass(frozen=True)
class Check:
    state: str
    reason: str
    outcome: str
    data: Any = None

    def metadata(self) -> dict[str, str]:
        return {"state": self.state, "reason": self.reason, "outcome": self.outcome}


def observe(loader: Callable[[], Any], outcome: str, reason: str, report_name: str) -> Check:
    """Keep planned skips, workflow outcomes, and observed report data separate."""
    if outcome == "skipped":
        if not reason:
            return Check("error", "Workflow skipped this check without recording a reason.", outcome)
        return Check("skipped", reason, outcome)
    if outcome not in {"", "success", "failure", "cancelled"}:
        return Check("error", f"Unsupported workflow outcome: {outcome}", outcome)
    try:
        data = loader()
    except ReportError as exc:
        return Check("error", str(exc), outcome)
    if outcome in {"failure", "cancelled"}:
        state = "failed" if outcome == "failure" else "cancelled"
        detail = ("The owning workflow step failed." if outcome == "failure" else
                  "The owning workflow step was cancelled.")
        return Check(state, detail + (" Report values are partial observations." if data is not None else
                                    f" No {report_name} report is available."), outcome, data)
    if data is None:
        state = "error" if outcome == "success" else "unavailable"
        return Check(state, f"{report_name} report missing; no successful result can be reported.", outcome)
    if outcome == "success":
        return Check("passed", "Workflow step succeeded and its report was read.", outcome, data)
    return Check("reported", "Report was read; the workflow outcome was not supplied.", outcome, data)


def collect_checks() -> dict[str, Check]:
    build = os.environ.get("BUILD_OUTCOME", "")
    checks = {
        "tests": observe(load_surefire, build, "Build and test step failed.", "Surefire/Failsafe"),
        "coverage": observe(load_jacoco, build, "Build and test step failed.", "JaCoCo"),
        "spotbugs": observe(load_spotbugs_count, build, "Build and test step failed.", "SpotBugs"),
        "mutation": observe(load_pitest, os.environ.get("MUTATION_OUTCOME", ""),
                            os.environ.get("MUTATION_REASON", os.environ.get("MUTATION_SKIP_REASON", "")), "PIT"),
        "dependencyCheck": observe(load_dependency_check,
                                   os.environ.get("DEPENDENCY_OUTCOME", os.environ.get("DEPENDENCY_CHECK_OUTCOME", "")),
                                   os.environ.get("DEPENDENCY_REASON", os.environ.get("DEPENDENCY_CHECK_SKIP_REASON", "")),
                                   "Dependency-Check"),
    }
    tests = checks["tests"]
    if tests.data and (tests.data["failures"] or tests.data["errors"]):
        checks["tests"] = Check("failed", "JUnit reports contain failures or errors.", tests.outcome, tests.data)
    bugs = checks["spotbugs"]
    if bugs.data and bugs.state == "passed":
        checks["spotbugs"] = Check("failed", "SpotBugs report contains findings.", bugs.outcome, bugs.data)
    return checks


def _escape(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ").replace("\r", " ")


def format_row(metric: str, value: str | list[str], detail: str | list[str]) -> str:
    cells = (metric, value, detail)
    return "| " + " | ".join("<br>".join(_escape(line) for line in (cell if isinstance(cell, list) else [cell]))
                             for cell in cells) + " |"


def bar(pct: float, width: int = 20) -> str:
    """Display the original block bar alongside a measured percentage."""
    filled = max(0, min(width, int(round(pct / 100 * width))))
    return "█" * filled + "░" * (width - filled)


def section_header() -> str:
    return f"### QA Metrics ({_escape(os.environ.get('MATRIX_OS', 'local'))}, JDK {_escape(os.environ.get('MATRIX_JAVA', 'local'))})"


def render_summary(checks: dict[str, Check]) -> str:
    scope = os.environ.get("TEST_SCOPE", "Not supplied")
    scope_reason = os.environ.get("TEST_SCOPE_REASON", "Test selection was not recorded by the caller.")
    coverage_scope = os.environ.get("COVERAGE_SCOPE", "")
    lines = [section_header(), "", f"**Test scope:** {_escape(scope)}", "",
             "| Metric | Result | Details |", "| --- | --- | --- |"]
    labels = {"tests": "Tests", "coverage": "Line coverage (JaCoCo)",
              "mutation": "Mutation score (PIT)", "spotbugs": "SpotBugs",
              "dependencyCheck": "Dependency-Check"}
    for key in ("tests", "coverage", "mutation", "spotbugs", "dependencyCheck"):
        check = checks[key]
        status = f"{STATUS_ICONS[check.state]} {STATUS_LABELS[check.state]}"
        value = status
        detail: str | list[str] = "See reason below."
        if check.state == "skipped" and check.reason.startswith("Runs once on Ubuntu / JDK 21;"):
            detail = "See Ubuntu / JDK 21"
        data = check.data
        if data is not None:
            if key == "tests":
                value = f"{STATUS_ICONS[check.state] if check.state == 'passed' else status} {data['executed']} executed"
                detail = f"{data['failures']} failures · {data['errors']} errors · {data['skipped']} skipped"
            elif key == "coverage":
                value = f"{STATUS_ICONS[check.state] if check.state == 'passed' else status} {data['pct']}% {bar(data['pct'])}"
                detail = f"{data['covered']} / {data['total']} lines covered"
            elif key == "mutation":
                value = f"{STATUS_ICONS[check.state] if check.state == 'passed' else status} {data['pct']}% {bar(data['pct'])}"
                outcomes = [f"{count} {name.lower().replace('_', ' ')}" for name, count in data['statuses'].items()]
                detail = [f"{data['detected']} detected / {data['total']} mutants"]
                detail.extend(" · ".join(outcomes[index:index + 3]) for index in range(0, len(outcomes), 3))
            elif key == "spotbugs":
                detail = f"{data} findings"
            elif key == "dependencyCheck":
                detail = [f"{data['vulnerable_dependencies']} affected / {data['dependencies']} scanned records",
                          f"{data['unique_advisories']} distinct advisory IDs · {data['vulnerabilities']} matches"]
        lines.append(format_row(labels[key], value, detail))
        if key == "dependencyCheck" and data is not None:
            counts = [f"{SEVERITY_ICONS[level]} {level.title()}: {data['severity'][level]}" for level in SEVERITY_ORDER]
            lines.append(format_row("Match severity", " ".join(counts),
                                    "Dependency/advisory matches"))

    lines += ["", "**Notes**", ""]
    for key, name in (("tests", "Tests"), ("coverage", "Coverage"), ("mutation", "Mutation"),
                      ("spotbugs", "SpotBugs"), ("dependencyCheck", "Dependency scan")):
        if checks[key].state != "passed":
            lines.append(f"- **{name} — {STATUS_LABELS[checks[key].state]}:** {_escape(checks[key].reason)}")
    lines.append(f"- **Scope:** {_escape(scope_reason)}")
    if tests := checks["tests"].data:
        lines += [f"- **Test reports:** {tests['tests']} discovered; Surefire: {tests['surefire']['executed']} executed; "
                  f"Failsafe: {(tests['failsafe'] or {}).get('executed', 0)} executed.",
                  f"- **Timing:** Summed report suite time: {tests['time']}s (not job wall time)."]
    lines.append("- **Coverage:** The table reports line coverage; the Maven gate checks instruction coverage.")
    if coverage_scope and coverage_scope.strip() != scope_reason.strip():
        lines.append(f"- **Coverage scope:** {_escape(coverage_scope)}")
    if checks["mutation"].data is not None:
        lines.append("- **Mutation score:** Detected mutations divided by generated mutations; individual PIT outcomes are listed separately.")
    if checks["dependencyCheck"].data is not None:
        lines.append("- **Dependency counts:** OWASP Dependency-Check records dependency/advisory matches. "
                     "One dependency can match several advisories; one advisory can affect several dependencies. "
                     "Severity counts describe dependency/advisory matches, not distinct IDs or affected records.")
    lines += ["- **Exclusions:** Tests excluded by a Maven profile never reach JUnit and are not included in its skipped count.",
              "- **Comparisons:** Compare coverage only when source revision, test selection, instrumentation, and runtime behavior match.", "",
              "Interactive dashboard: `target/site/qa-dashboard/index.html` in the `quality-reports-*` artifact.",
              "Artifacts contain observed reports; skipped checks do not have a report.", ""]
    return "\n".join(lines)


def _dashboard_data(checks: dict[str, Check]) -> dict[str, Any]:
    test = checks["tests"].data
    coverage = checks["coverage"].data
    mutation = checks["mutation"].data
    dep = checks["dependencyCheck"].data
    return {
        "schemaVersion": 2,
        "run": {
            "repo": os.environ.get("GITHUB_REPOSITORY", "contact-suite-spring-react"),
            "workflow": os.environ.get("GITHUB_WORKFLOW", "local"),
            "os": os.environ.get("MATRIX_OS", os.environ.get("RUNNER_OS", "local")),
            "jdk": os.environ.get("MATRIX_JAVA", "local"),
            "branch": os.environ.get("GITHUB_REF_NAME", "local"),
            "commit": os.environ.get("GITHUB_SHA", "local"),
            "author": os.environ.get("GITHUB_ACTOR", "local"),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "testScope": os.environ.get("TEST_SCOPE", "Not supplied"),
            "testScopeReason": os.environ.get("TEST_SCOPE_REASON", "Test selection was not recorded."),
        },
        "checks": {key: check.metadata() for key, check in checks.items()},
        "tests": {"total": test["tests"], "executed": test["executed"],
                  "passed": test["executed"] - test["failures"] - test["errors"],
                  "failed": test["failures"], "errors": test["errors"], "skipped": test["skipped"],
                  "duration": test["time"], "surefire": test["surefire"], "failsafe": test["failsafe"]} if test else None,
        "coverage": {"percent": coverage["pct"], "covered": coverage["covered"], "total": coverage["total"]} if coverage else None,
        "mutation": {"percent": mutation["pct"], "killed": mutation["killed"], "survived": mutation["survived"],
                     "noCoverage": mutation["no_coverage"], "detected": mutation["detected"], "total": mutation["total"],
                     "statuses": mutation["statuses"]} if mutation else None,
        "spotbugs": {"issues": checks["spotbugs"].data} if checks["spotbugs"].data is not None else None,
        "dependencyCheck": {"scanned": dep["dependencies"], "vulnerableDeps": dep["vulnerable_dependencies"],
                            "uniqueAdvisories": dep["unique_advisories"], "findings": dep["vulnerabilities"],
                            "vulnerabilities": {key.lower(): value for key, value in dep["severity"].items()},
                            "engineVersion": dep["engine_version"], "dataSources": dep["data_sources"]} if dep else None,
    }


def write_dashboard(checks: dict[str, Check]) -> None:
    directory = TARGET / "site" / "qa-dashboard"
    dist = ROOT / "ui" / "qa-dashboard" / "dist"
    if dist.exists():
        shutil.rmtree(directory, ignore_errors=True)
        shutil.copytree(dist, directory)
    else:
        directory.mkdir(parents=True, exist_ok=True)
    (directory / "metrics.json").write_text(json.dumps(_dashboard_data(checks), indent=2), encoding="utf-8")
    helper = ROOT / "scripts" / "serve_quality_dashboard.py"
    if helper.exists():
        shutil.copy(helper, TARGET / "site" / "serve_quality_dashboard.py")


def maybe_update_badges(checks: dict[str, Check]) -> None:
    if os.environ.get("UPDATE_BADGES", "").lower() not in {"1", "true", "yes"}:
        return
    directory = Path(os.environ.get("BADGE_OUTPUT_DIR", BADGES_DIR))
    directory.mkdir(parents=True, exist_ok=True)
    definitions = {"jacoco.json": ("JaCoCo", "coverage"), "mutation.json": ("PIT", "mutation"),
                   "spotbugs.json": ("SpotBugs", "spotbugs"), "dependency.json": ("OWASP DC", "dependencyCheck")}
    for filename, (label, key) in definitions.items():
        check = checks[key]
        message = STATUS_LABELS[check.state].lower()
        color = "DC2626" if check.state in {"error", "failed"} else "9CA3AF"
        if check.state == "passed":
            if key in {"coverage", "mutation"}:
                message = f"{check.data['pct']:.1f}%"
                color = "16A34A" if check.data["pct"] >= 90 else "F59E0B"
            elif key == "spotbugs":
                message = f"{check.data} findings"
                color = "16A34A" if check.data == 0 else "DC2626"
            else:
                message = f"{check.data['vulnerabilities']} matches"
                color = "16A34A" if check.data["vulnerabilities"] == 0 else "DC2626"
        payload = {"schemaVersion": 1, "label": label, "message": message, "color": color}
        (directory / filename).write_text(json.dumps(payload), encoding="utf-8")


def main() -> int:
    checks = collect_checks()
    summary = render_summary(checks)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(summary)
    else:
        print(summary)
    write_dashboard(checks)
    maybe_update_badges(checks)
    return int(any(check.state in {"error", "failed", "cancelled"} for check in checks.values()))


if __name__ == "__main__":
    sys.exit(main())
