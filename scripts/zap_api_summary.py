#!/usr/bin/env python3
"""Fail closed when ZAP has not completed its active/passive analysis and reports."""

import json
import os
from pathlib import Path
import re
import sys


def response_counts(state):
    counts = state.get("response_code_counts")
    if type(counts) is not dict or state.get("response_stats_error") is not None:
        return None
    if any(type(key) is not str or not re.fullmatch(r"[1-5][0-9]{2}", key) or type(value) is not int or value < 0
           for key, value in counts.items()):
        return None
    return counts if sum(counts.values()) > 0 else None


def describe(outcome, cancelled, state, reports_present):
    if cancelled or outcome == "cancelled":
        return "Incomplete", "The scan was cancelled or interrupted; no completed security result is claimed."
    if outcome == "skipped":
        return "Skipped", "The scan did not run because a required setup, build, or application-startup step did not succeed."
    if not isinstance(state, dict) or type(state.get("schemaVersion")) is not int or state["schemaVersion"] != 2:
        return "Incomplete", "The expected scan-completion metadata is missing or invalid."
    if any(type(state.get(key)) is not int or state[key] != 0 for key in ("native_scan_limit_minutes", "native_rule_limit_minutes")):
        return "Incomplete", "A native scan/rule time limit could truncate validation; completion is not established."
    if type(state.get("request_timeout_seconds")) is not int or state["request_timeout_seconds"] != 10:
        return "Incomplete", "The configured 10-second request timeout was not verified."
    if not all(state.get(key) is True for key in ("active_complete", "passive_complete", "scan_complete")):
        return "Incomplete", "The full active scan and passive analysis did not finish. The action has a 20-minute deadline inside the 30-minute job budget."
    if not reports_present or any(type(state.get(key)) is not int or state[key] < 0 for key in ("fail_rules", "warn_rules", "pass_rules")):
        return "Report error", "Expected reports or measured rule counts are missing or invalid."
    counts = response_counts(state)
    limited = counts.get("429", 0) if counts is not None else None
    if state["fail_rules"] > 0:
        reason = "The completed scan reported findings in rules configured as FAIL."
        if limited:
            reason += f" It also observed {limited} HTTP 429 responses; throughput coverage is inconclusive."
        elif counts is None:
            reason += " HTTP response statistics are unavailable or invalid, so throughput coverage is also unverified."
        return "Failed policy", reason
    if counts is None:
        return "Inconclusive", "HTTP response statistics are missing, invalid, or contain no observed traffic; absence of throttling is not established."
    if limited:
        return "Inconclusive", f"The scan observed {limited} HTTP 429 responses. Throttling interfered with the throughput fixture; no clean scan is claimed."
    if outcome != "success":
        return "Execution error", "The scan action failed; available reports do not override that failure."
    return "Passed", "The complete scan passed the configured FAIL policy with measured HTTP traffic and no HTTP 429 responses. WARN findings remain visible for review."


def load_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def main():
    state = load_json(Path("zap-api-state.json"))
    report = load_json(Path("report_json.json"))
    html = Path("report_html.html")
    reports_present = isinstance(report, dict) and isinstance(report.get("site"), list) and bool(report["site"]) and html.is_file() and html.stat().st_size > 0
    status, reason = describe(os.environ.get("ZAP_OUTCOME", ""), os.environ.get("RUN_CANCELLED") == "true", state, reports_present)
    lines = ["## ZAP API scan", "", f"**Status: {status}.** {reason}", ""]
    if isinstance(state, dict):
        progress = state.get("last_progress")
        if type(progress) is int and 0 <= progress <= 100:
            lines.append(f"Last recorded active-scan progress: {progress}%.")
            lines.append("")
        for label, key in (("Rules with FAIL findings", "fail_rules"), ("Rules with WARN findings", "warn_rules"), ("Rules without findings", "pass_rules")):
            value = state.get(key)
            if type(value) is int and value >= 0:
                lines.append(f"- {label}: {value}")
        counts = response_counts(state)
        if counts is not None:
            lines.extend(["", f"Observed HTTP responses: {sum(counts.values())}; HTTP 429 responses: {counts.get('429', 0)}.", "", "| HTTP status | Responses |", "| --- | ---: |"])
            lines.extend(f"| {key} | {value} |" for key, value in sorted(counts.items()))
        else:
            lines.extend(["", "HTTP response counts: unavailable or invalid; zero throttled responses is not assumed."])
    lines.extend(["", "Scope: public and unauthenticated API responses in a disposable throughput fixture. Authentication and finite rate limiting remain enabled; only this ZAP API job sets login, registration, and API bucket capacities to 10,000 requests per 60 seconds each. This scan does not validate production throttle thresholds or establish authenticated-route coverage. Production defaults, the baseline/browser job, the API fuzzer, and dedicated rate-limit tests remain unchanged.", "", "The `zap-api-report` artifact contains any available reports and completion metadata. Incomplete or inconclusive attempts remain failed; configured FAIL findings are never suppressed.", ""])
    summary = "\n".join(lines)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(path).open("a", encoding="utf-8") as handle:
            handle.write(summary)
    else:
        print(summary)
    return 0 if status == "Passed" else 1


if __name__ == "__main__":
    sys.exit(main())
