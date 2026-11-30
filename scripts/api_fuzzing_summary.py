#!/usr/bin/env python3
"""Distinguish completed API checks from execution failures and incomplete runs."""

import os
from pathlib import Path
import sys
import xml.etree.ElementTree as ET


JUNIT = Path("target/schemathesis-reports/junit.xml")
EVENTS = Path("target/schemathesis-reports/events.ndjson")
PREREQUISITES = {
    "INSTALL_OUTCOME": "tool installation", "BUILD_OUTCOME": "application build",
    "START_OUTCOME": "application launch", "READY_OUTCOME": "application readiness",
    "SCHEMA_OUTCOME": "OpenAPI export",
}


def describe(outcome, exit_code, cancelled, has_junit, prerequisites):
    code = int(exit_code) if exit_code.isascii() and exit_code.isdecimal() and len(exit_code) <= 3 else None
    if cancelled or outcome == "cancelled" or code == 130:
        return "Cancelled", "The run was cancelled or interrupted before completion; available reports are partial evidence."
    if code == 124:
        return "Timed out", "The scanner exceeded its 15-minute process deadline. Validation is incomplete; available reports are partial evidence."
    if outcome == "skipped":
        failed = [label for key, label in PREREQUISITES.items() if prerequisites.get(key) in {"failure", "cancelled"}]
        reason = "Required prerequisite did not succeed: " + ", ".join(failed) if failed else "Earlier required setup steps did not complete"
        return "Skipped", reason + "; API fuzzing did not run."
    if outcome == "success" and code == 0:
        if not has_junit:
            return "Execution error", "The scanner reported success but its required JUnit report is missing, invalid, contradictory, or contains no executed cases."
        return "Passed", "The configured server-error and response-schema checks completed for the unauthenticated requests generated in this run."
    if outcome == "failure" and code == 1:
        return "Validation failed", "Schemathesis reported failed checks or request execution errors (exit 1). Inspect the JUnit, event, and console reports for the specific cause; this exit code is not a vulnerability count."
    if code == 2:
        return "Execution error", "Schemathesis could not complete validation (exit 2): options, configuration, schema loading, an internal error, or no executable tests."
    if code == 0:
        return "Execution error", "The workflow step failed after the scanner returned 0; a complete successful run was not established."
    if code is None:
        return "Execution error", "The fuzzing step did not record a completed scanner exit code; no check result can be claimed."
    return "Execution error", f"The scanner process exited unexpectedly with code {code}; this is not a completed check result."


def has_valid_junit(path):
    try:
        root = ET.parse(path).getroot()
        if root.tag not in {"testsuites", "testsuite"}:
            return False
        cases = root.findall(".//testcase")
        if not any(case.find("skipped") is None for case in cases):
            return False
        if root.findall(".//failure") or root.findall(".//error"):
            return False
        # Reject aggregate failure/error evidence too, even if a malformed report
        # omitted the corresponding testcase child.
        for suite in (root, *root.findall(".//testsuite")):
            for name in ("failures", "errors"):
                if name in suite.attrib and int(suite.attrib[name]) != 0:
                    return False
        return True
    except (OSError, ET.ParseError, ValueError):
        return False


def main():
    state, reason = describe(
        os.environ.get("FUZZING_OUTCOME", ""), os.environ.get("FUZZING_EXIT_CODE", ""),
        os.environ.get("RUN_CANCELLED", "").lower() == "true", has_valid_junit(JUNIT), os.environ,
    )
    lines = ["## API Fuzzing Results", "", f"### Status: {state}", "", reason, "",
             "Checks: `not_a_server_error`, `response_schema_conformance`. Per-request timeout: 10 seconds.",
             "", "Scope: public and unauthenticated responses. Authentication and rate limiting remain enabled; protected routes may return 401/403 and rate-limited requests may return 429. A pass does not establish authenticated-route coverage.",
             "", "### Available artifacts", ""]
    if Path("target/openapi/openapi.json").is_file():
        lines.append("- `openapi-spec`: exported OpenAPI specification.")
    available = [str(path) for path in (Path("target/schemathesis-output.txt"), JUNIT, EVENTS, Path("app.log")) if path.is_file()]
    if available:
        lines.append("- `api-fuzzing-results`: " + ", ".join(f"`{path}`" for path in available) + ".")
    if not JUNIT.is_file():
        lines.append("- A JUnit report was not produced for this attempt.")
    summary = "\n".join(lines) + "\n"
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(path).open("a", encoding="utf-8") as handle:
            handle.write(summary)
    else:
        print(summary)
    return 0 if state == "Passed" else 1


if __name__ == "__main__":
    sys.exit(main())
