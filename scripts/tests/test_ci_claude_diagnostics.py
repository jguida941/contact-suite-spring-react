"""Verify failure diagnostics cannot expose arbitrary execution content."""

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


SOURCE = Path(__file__).resolve().parents[1] / "claude_review_diagnostics.py"
SPEC = importlib.util.spec_from_file_location("claude_diagnostics", SOURCE)
DIAGNOSTICS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(DIAGNOSTICS)


class ClaudeDiagnosticsTests(unittest.TestCase):
    def test_assistant_error_survives_success_subtype_without_exposing_raw_content(self):
        secret = "credential-value-that-must-never-appear"
        messages = [
            {"type": "assistant", "error": "authentication_failed", "message": {"content": secret}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "content": secret}]}},
            {"type": "result", "subtype": "success", "is_error": True, "num_turns": 1,
             "duration_ms": 1842, "result": secret, "errors": [secret], "api_error_status": 401},
        ]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            execution = root / "execution.json"
            execution.write_text(json.dumps(messages))
            summary = root / "summary.md"
            output = io.StringIO()
            with patch.dict(os.environ, {"CLAUDE_EXECUTION_FILE": str(execution), "RUNNER_TEMP": temporary,
                                         "GITHUB_STEP_SUMMARY": str(summary)}), contextlib.redirect_stdout(output):
                DIAGNOSTICS.main()
            self.assertNotIn(secret, output.getvalue() + summary.read_text())
            self.assertIn('"assistant_error_codes": [\n    "authentication_failed"', summary.read_text())
            self.assertIn('"is_error": true', summary.read_text())
            self.assertIn('"api_error_status": 401', summary.read_text())

    def test_unknown_enums_and_invalid_scalars_remain_unknown(self):
        diagnostic = DIAGNOSTICS.summarize([
            {"type": "assistant", "error": "unsafe arbitrary text"},
            {"type": "result", "subtype": "unsafe arbitrary text", "is_error": "true",
             "num_turns": True, "duration_ms": float("inf"), "api_error_status": 123456789},
        ])
        self.assertNotIn("unsafe arbitrary text", json.dumps(diagnostic))
        self.assertEqual([], diagnostic["assistant_error_codes"])
        for field in ("result_subtype", "is_error", "num_turns", "duration_ms", "api_error_status"):
            self.assertIsNone(diagnostic[field])
        self.assertIn("unknown", diagnostic["reason"])

    def test_zero_usage_does_not_imply_authentication_failure(self):
        diagnostic = DIAGNOSTICS.summarize([
            {"type": "result", "subtype": "success", "is_error": True, "num_turns": 1, "modelUsage": {}},
        ])
        self.assertEqual([], diagnostic["assistant_error_codes"])
        self.assertIn("unknown", diagnostic["reason"])

    def test_missing_invalid_or_outside_runner_output_stays_unavailable(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "output.json"
            path.write_text("not JSON")
            for execution, runner in (("", temporary), (str(path), temporary), (str(path), str(path / "inside"))):
                with self.subTest(execution=execution, runner=runner):
                    diagnostic = DIAGNOSTICS.read_diagnostic(execution, runner)
                    self.assertEqual("unavailable", diagnostic["diagnostic_state"])
                    self.assertIn("unknown", diagnostic["reason"])


if __name__ == "__main__":
    unittest.main()
