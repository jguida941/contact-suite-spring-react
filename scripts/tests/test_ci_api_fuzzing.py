"""Exercise the actual fuzzing shell boundary and result-state classification."""

import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("api_fuzzing_summary", ROOT / "scripts/api_fuzzing_summary.py")
SUMMARY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SUMMARY)


class ApiFuzzingTests(unittest.TestCase):
    def test_real_workflow_command_preserves_failures_and_both_checks(self):
        workflow = yaml.safe_load((ROOT / ".github/workflows/api-fuzzing.yml").read_text())
        step = next(step for step in workflow["jobs"]["api-fuzz"]["steps"] if step.get("id") == "fuzzing")
        self.assertNotIn("continue-on-error", step)
        for code, report in ((0, True), (1, True), (2, False), (124, False), (130, False), (0, False)):
            with self.subTest(code=code, report=report), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                stub = root / "schemathesis"
                stub.write_text('#!/bin/bash\nprintf "%s\\n" "$@" > "$CALLS"\nif [ "$WRITE_REPORT" = true ]; then echo "<testsuites/>" > target/schemathesis-reports/junit.xml; fi\nexit "$SCANNER_EXIT"\n')
                stub.chmod(0o755)
                output = root / "output"
                result = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", step["run"]], cwd=root,
                                        env={**os.environ, "PATH": f"{root}:{os.environ['PATH']}", "CALLS": str(root / "calls"),
                                             "SCANNER_EXIT": str(code), "WRITE_REPORT": str(report).lower(), "GITHUB_OUTPUT": str(output)},
                                        capture_output=True, text=True, check=False)
                self.assertEqual(code if code or report else 1, result.returncode)
                self.assertIn(f"fuzzing_exit_code={code}", output.read_text())
                args = (root / "calls").read_text().splitlines()
                self.assertEqual(1, args.count("--checks"))
                self.assertEqual("not_a_server_error,response_schema_conformance", args[args.index("--checks") + 1])
                self.assertEqual("10.0", args[args.index("--request-timeout") + 1])
                self.assertEqual("junit,ndjson", args[args.index("--report") + 1])
                self.assertEqual("target/schemathesis-reports/junit.xml", args[args.index("--report-junit-path") + 1])
                self.assertEqual("target/schemathesis-reports/events.ndjson", args[args.index("--report-ndjson-path") + 1])
                self.assertNotIn("--phases", args)
                self.assertNotIn("--max-examples", args)

    def test_summary_separates_findings_errors_skips_and_cancellation(self):
        cases = [
            ("success", "0", False, True, {}, "Passed"),
            ("success", "0", False, False, {}, "Execution error"),
            ("failure", "1", False, True, {}, "Validation failed"),
            ("failure", "2", False, False, {}, "Execution error"),
            ("failure", "127", False, False, {}, "Execution error"),
            ("failure", "124", False, False, {}, "Timed out"),
            ("failure", "", False, False, {}, "Execution error"),
            ("failure", "130", False, False, {}, "Cancelled"),
            ("cancelled", "", True, False, {}, "Cancelled"),
            ("skipped", "", False, False, {"BUILD_OUTCOME": "failure"}, "Skipped"),
            ("success", "1", False, True, {}, "Execution error"),
        ]
        for outcome, code, cancelled, junit, prerequisites, expected in cases:
            with self.subTest(outcome=outcome, code=code, cancelled=cancelled, junit=junit):
                state, reason = SUMMARY.describe(outcome, code, cancelled, junit, prerequisites)
                self.assertEqual(expected, state)
                self.assertTrue(reason)
                if expected == "Skipped":
                    self.assertIn("application build", reason)

    def test_junit_evidence_requires_actual_execution_records(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "junit.xml"
            for xml, expected in (("invalid", False), ("<testsuites/>", False),
                                  ('<testsuites><testsuite><testcase name="GET /ok"/></testsuite></testsuites>', True),
                                  ('<testsuite><testcase name="failed"><failure/></testcase></testsuite>', False),
                                  ('<testsuite><testcase name="error"><error/></testcase></testsuite>', False),
                                  ('<testsuite><testcase name="skipped"><skipped/></testcase></testsuite>', False),
                                  ('<testsuite failures="1"><testcase name="contradiction"/></testsuite>', False),
                                  ('<testsuite errors="1"><testcase name="contradiction"/></testsuite>', False),
                                  ('<testsuite><testcase name="ok"/><testcase name="skipped"><skipped/></testcase></testsuite>', True)):
                path.write_text(xml)
                self.assertEqual(expected, SUMMARY.has_valid_junit(path))


if __name__ == "__main__":
    unittest.main()
