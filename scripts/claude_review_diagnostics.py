#!/usr/bin/env python3
"""Publish only allowlisted failure metadata, never Claude's raw output or errors."""

import json
import os
from pathlib import Path


# SDKAssistantMessageError and SDKResultMessage, documented by the provider:
# https://code.claude.com/docs/en/agent-sdk/typescript#sdkassistantmessage
# Unknown future values remain unknown; they are never printed verbatim.
ERROR_CODES = frozenset({
    "authentication_failed", "oauth_org_not_allowed", "account_on_hold",
    "billing_error", "rate_limit", "overloaded", "invalid_request",
    "model_not_found", "server_error", "max_output_tokens",
    "cloud_credential_error", "unknown",
})
RESULT_SUBTYPES = frozenset({
    "success", "error_max_turns", "error_during_execution",
    "error_max_budget_usd", "error_max_structured_output_retries",
})
MAX_BYTES = 8 * 1024 * 1024


def bounded_int(value, maximum):
    return value if type(value) is int and 0 <= value <= maximum else None


def summarize(messages):
    """No arbitrary string from the execution file may cross this boundary."""
    if not isinstance(messages, list):
        return {"diagnostic_state": "invalid_execution_file", "reason": "Execution metadata has an unsupported shape; the failure cause is unknown."}
    records = [message for message in messages if isinstance(message, dict)]
    codes = sorted({
        message["error"] for message in records
        if message.get("type") == "assistant"
        and isinstance(message.get("error"), str) and message["error"] in ERROR_CODES
    })
    results = [message for message in records if message.get("type") == "result"]
    result = results[-1] if results else {}
    subtype = result.get("subtype")
    subtype = subtype if isinstance(subtype, str) and subtype in RESULT_SUBTYPES else None
    if codes:
        reason = "SDK assistant error category: " + ", ".join(codes) + "."
    elif subtype and subtype != "success":
        reason = "SDK result category: " + subtype + ". No more specific safe error category was available."
    else:
        reason = "The action failed without a recognized SDK error category; the cause is unknown."
    return {
        "diagnostic_state": "metadata_available" if results or codes else "no_result_metadata",
        "reason": reason,
        "assistant_error_codes": codes,
        "result_subtype": subtype,
        "is_error": result.get("is_error") if type(result.get("is_error")) is bool else None,
        "num_turns": bounded_int(result.get("num_turns"), 1_000_000),
        "duration_ms": bounded_int(result.get("duration_ms"), 604_800_000),
        "api_error_status": result.get("api_error_status") if type(result.get("api_error_status")) is int and 400 <= result["api_error_status"] <= 599 else None,
    }


def read_diagnostic(execution_file, runner_temp):
    unavailable = {"diagnostic_state": "unavailable", "reason": "The failed action did not provide readable execution metadata; the cause is unknown."}
    if not execution_file or not runner_temp:
        return unavailable
    try:
        path = Path(execution_file).resolve()
        if not path.is_relative_to(Path(runner_temp).resolve()) or not path.is_file():
            return unavailable
        with path.open("rb") as handle:
            raw = handle.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            return unavailable
        return summarize(json.loads(raw))
    except (OSError, ValueError, RuntimeError):
        return unavailable


def main():
    diagnostic = read_diagnostic(os.environ.get("CLAUDE_EXECUTION_FILE"), os.environ.get("RUNNER_TEMP"))
    print("Claude Code Review failed: " + diagnostic["reason"])
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as handle:
            handle.write("## Claude Code Review failure metadata\n\n")
            handle.write("The review failed. Only allowlisted SDK metadata is shown; no transcript or raw error text is published.\n\n")
            handle.write("```json\n" + json.dumps(diagnostic, indent=2) + "\n```\n")


if __name__ == "__main__":
    main()
