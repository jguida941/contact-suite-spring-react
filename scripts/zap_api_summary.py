#!/usr/bin/env python3
"""Fail closed when ZAP has not completed its active/passive analysis and reports."""

import json
import os
from pathlib import Path
import sys


def describe(outcome, cancelled, state, reports_present):
    if cancelled or outcome == "cancelled":
        return "Incomplete", "The scan was cancelled or interrupted; no completed security result is claimed."
    if outcome == "skipped":
        return "Skipped", "The scan did not run because a required setup, build, or application-startup step did not succeed."
    if not isinstance(state, dict) or type(state.get("schemaVersion")) is not int or state["schemaVersion"] != 1:
        return "Incomplete", "The expected scan-completion metadata is missing or invalid."
    if any(type(state.get(key)) is not int or state[key] != 0 for key in ("native_scan_limit_minutes", "native_rule_limit_minutes")):
        return "Incomplete", "A native scan/rule time limit could truncate validation; completion is not established."
    if type(state.get("request_timeout_seconds")) is not int or state["request_timeout_seconds"] != 10:
        return "Incomplete", "The configured 10-second request timeout was not verified."
    if not all(state.get(key) is True for key in ("active_complete", "passive_complete", "scan_complete")):
        return "Incomplete", "The full active scan and passive analysis did not finish. The action has a 20-minute deadline inside the 30-minute job budget."
    if not reports_present or any(type(state.get(key)) is not int or state[key] < 0 for key in ("fail_rules", "warn_rules", "pass_rules")):
        return "Report error", "Expected reports or measured rule counts are missing or invalid."
    if state["fail_rules"] > 0:
        return "Failed policy", "The completed scan reported findings in rules configured as FAIL."
    if outcome != "success":
        return "Execution error", "The scan action failed; available reports do not override that failure."
    return "Passed", "The complete scan passed the configured FAIL policy. WARN findings remain visible for review."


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
    lines.extend(["", "Scope: public and unauthenticated API responses; authentication and rate limiting remain enabled. This scan does not establish authenticated-route coverage.", "", "The `zap-api-report` artifact contains any available reports and completion metadata. Incomplete attempts remain failed.", ""])
    summary = "\n".join(lines)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(path).open("a", encoding="utf-8") as handle:
            handle.write(summary)
    else:
        print(summary)
    return 0 if status == "Passed" else 1


if __name__ == "__main__":
    sys.exit(main())
