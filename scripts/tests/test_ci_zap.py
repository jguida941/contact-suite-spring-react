"""Verify the full-scan completion boundary without replacing the ZAP scanner."""

import contextlib
from importlib.machinery import SourceFileLoader
import importlib.util
import io
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import yaml


ROOT = Path(__file__).resolve().parents[2]


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SUMMARY = load_script("zap_api_summary")


class ZapTests(unittest.TestCase):
    def test_hosted_browser_gate_uses_packaged_app_and_keeps_independent_scan(self):
        workflow = yaml.safe_load((ROOT / ".github/workflows/zap-scan.yml").read_text())
        job = workflow["jobs"]["zap-baseline"]
        self.assertEqual("ubuntu-24.04", job["runs-on"])
        self.assertEqual("ubuntu-latest", workflow["jobs"]["zap-api-scan"]["runs-on"])
        steps = {step["id"]: step for step in job["steps"] if step.get("id")}
        node = next(step for step in job["steps"] if step.get("uses", "").startswith("actions/setup-node@"))
        self.assertEqual("22", node["with"]["node-version"])
        install = steps["browser-install"]
        self.assertEqual("npx --no-install playwright install --with-deps chromium", install["run"])
        self.assertEqual("ui/contact-app", install["working-directory"])
        browser = steps["browser"]
        self.assertIn("steps.start.outcome == 'success'", browser["if"])
        self.assertIn("steps.browser-install.outcome == 'success'", browser["if"])
        self.assertEqual("http://127.0.0.1:8080", browser["env"]["CSP_BASE_URL"])
        self.assertIn("npx --no-install playwright test --config=playwright.csp.config.ts", browser["run"])
        self.assertLess(install["timeout-minutes"] + browser["timeout-minutes"], job["timeout-minutes"])
        self.assertNotIn("continue-on-error", browser)
        scan = next(step for step in job["steps"] if step.get("uses", "").startswith("zaproxy/"))
        self.assertIn("!cancelled()", scan["if"])
        self.assertIn("steps.start.outcome == 'success'", scan["if"])
        self.assertLess(job["steps"].index(steps["start"]), job["steps"].index(browser))
        self.assertLess(job["steps"].index(browser), job["steps"].index(scan))
        artifact = next(step for step in job["steps"] if step.get("with", {}).get("name") == "csp-browser-report")
        self.assertLess(job["steps"].index(browser), job["steps"].index(artifact))
        self.assertLess(job["steps"].index(artifact), job["steps"].index(scan))
        self.assertEqual("always()", artifact["if"])
        self.assertEqual(7, artifact["with"]["retention-days"])
        self.assertIn("ui/contact-app/test-results/csp/", artifact["with"]["path"])

    def test_browser_gate_requires_real_passing_records_and_measured_time(self):
        workflow = yaml.safe_load((ROOT / ".github/workflows/zap-scan.yml").read_text())
        step = next(step for step in workflow["jobs"]["zap-baseline"]["steps"] if step.get("id") == "browser")
        valid = {
            "stats": {"expected": 1, "unexpected": 0, "flaky": 0, "skipped": 0, "duration": 1250},
            "errors": [], "suites": [{"specs": [{"tests": [{"expectedStatus": "passed", "results": [{"status": "passed"}]}]}]}],
        }
        skipped = {**valid, "stats": {**valid["stats"], "expected": 0, "skipped": 1}}
        contradictory = {**valid, "suites": [{"specs": [{"tests": [{"expectedStatus": "passed", "results": [{"status": "failed"}]}]}]}]}
        for code, report, expected in ((0, valid, True), (1, valid, False), (0, None, False),
                                       (0, skipped, False), (0, contradictory, False),
                                       (0, {**valid, "errors": [{"message": "incomplete"}]}, False)):
            with self.subTest(code=code, report=report), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                source = root / "fixture.json"
                source.write_text(json.dumps(report))
                stub = root / "npx"
                stub.write_text('#!/bin/bash\nprintf "%s\\n" "$@" > "$CALLS"\nif [ "$WRITE_REPORT" = true ]; then mkdir -p test-results/csp; cp "$REPORT_FIXTURE" test-results/csp/results.json; fi\nexit "$BROWSER_EXIT"\n')
                stub.chmod(0o755)
                summary = root / "summary"
                result = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", step["run"]], cwd=root,
                                        env={**os.environ, "PATH": f"{root}:{os.environ['PATH']}", "CALLS": str(root / "calls"),
                                             "WRITE_REPORT": str(report is not None).lower(), "REPORT_FIXTURE": str(source),
                                             "BROWSER_EXIT": str(code), "GITHUB_STEP_SUMMARY": str(summary)},
                                        capture_output=True, text=True, check=False)
                self.assertEqual(expected, result.returncode == 0)
                if expected:
                    self.assertIn("Tests passed: 1", summary.read_text())
                    self.assertIn("Playwright elapsed time: 1.25 seconds", summary.read_text())
                else:
                    self.assertFalse(summary.exists())
                self.assertEqual(["--no-install", "playwright", "test", "--config=playwright.csp.config.ts"], (root / "calls").read_text().splitlines())

    def test_both_packaged_dast_apps_explicitly_select_strict_csp(self):
        workflow = yaml.safe_load((ROOT / ".github/workflows/zap-scan.yml").read_text())
        for name, job in workflow["jobs"].items():
            with self.subTest(job=name), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                (root / "target").mkdir()
                (root / "target/application.jar").touch()
                executable = root / "bin"
                executable.mkdir()
                (executable / "java").write_text('#!/bin/bash\nprintf "%s\\n" "$@" > "$JAVA_ARGS"\n')
                (executable / "curl").write_text('#!/bin/bash\necho \'{"status":"UP"}\'\n')
                for command in executable.iterdir():
                    command.chmod(0o755)
                launch = next(step["run"] for step in job["steps"] if step.get("name") == "Start application")
                result = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", launch], cwd=root,
                                        env={**os.environ, "PATH": f"{executable}:{os.environ['PATH']}",
                                             "JAVA_ARGS": str(root / "java-args"), "POSTGRES_DB": "testdb",
                                             "POSTGRES_USER": "testuser", "POSTGRES_PASSWORD": "testpassword",
                                             "JWT_SECRET": "test-only-jwt"},
                                        capture_output=True, text=True, check=False)
                self.assertEqual(0, result.returncode, result.stderr)
                args = (root / "java-args").read_text().splitlines()
                self.assertEqual(["--csp.relaxed=false"], [arg for arg in args if arg.startswith("--csp.relaxed=")])
                self.assertIn("--spring.profiles.active=dev", args)
                self.assertIn("--spring.datasource.url=jdbc:postgresql://localhost:5432/testdb", args)
                limits = [arg for arg in args if arg.startswith("--rate-limit.")]
                expected = [f"--rate-limit.{kind}.{key}={value}" for kind in ("login", "register", "api")
                            for key, value in (("requests", 10000), ("duration-seconds", 60))]
                self.assertEqual(expected if name == "zap-api-scan" else [], limits)

    def test_official_loader_imports_hooks_without_a_file_attribute(self):
        # Match zap_common.load_custom_hooks, which does not use module_from_spec.
        loader = SourceFileLoader("zap_hooks", str(ROOT / "scripts/zap_api_hooks.py"))
        hooks = ModuleType(loader.name)
        self.assertFalse(hasattr(hooks, "__file__"))
        loader.exec_module(hooks)
        self.assertEqual(Path("/zap/wrk/zap-api-state.json"), hooks.STATE_FILE)
        self.assertIsNone(hooks.STATE["last_progress"])

    def test_full_hook_lifecycle_preserves_arguments_and_measures_completion(self):
        hooks = load_script("zap_api_hooks")
        zap = SimpleNamespace(
            network=SimpleNamespace(set_connection_timeout=Mock(return_value="OK"), get_connection_timeout="10"),
            ascan=SimpleNamespace(option_max_scan_duration_in_mins="0", option_max_rule_duration_in_mins="0"),
            pscan=SimpleNamespace(records_to_scan="0"),
            stats=SimpleNamespace(option_in_memory_enabled="true", site_stats=Mock(return_value=[{"stats.code.200": 2, "stats.code.401": 5}])),
        )
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()) as output, patch.object(hooks.logging, "getLogger", return_value=Mock(handlers=[])):
            hooks.STATE_FILE = Path(temporary) / "state.json"
            self.assertEqual((zap, "target"), hooks.zap_started(zap, "target"))
            self.assertIsNone(json.loads(hooks.STATE_FILE.read_text())["last_progress"])
            self.assertEqual((zap, "target", "Default Policy"), hooks.zap_active_scan(zap, "target", "Default Policy"))
            self.assertEqual("Incomplete", SUMMARY.describe("success", False, hooks.STATE, True)[0])
            progress = hooks.SafeProgress()
            progress.emit(logging.LogRecord("root", logging.DEBUG, "", 0, "HTTP request contains private-payload", (), None))
            progress.emit(logging.LogRecord("root", logging.DEBUG, "", 0, "Active Scan progress %: 45", (), None))
            self.assertEqual(45, json.loads(hooks.STATE_FILE.read_text())["last_progress"])
            self.assertNotIn("private-payload", output.getvalue())
            hooks.zap_active_scan_wrap(None)
            self.assertEqual((zap, "target", [], {}), hooks.zap_get_alerts(zap, "target", [], {}))
            hooks.zap_pre_shutdown(zap)
            hooks.pre_exit(0, 3, 10)
            state = json.loads(hooks.STATE_FILE.read_text())
            self.assertEqual("Passed", SUMMARY.describe("success", False, state, True)[0])
            self.assertEqual(3, state["warn_rules"])
            self.assertEqual({"200": 2, "401": 5}, state["response_code_counts"])
            zap.network.set_connection_timeout.assert_called_once_with(10)

    def test_response_statistics_require_the_official_wire_shape_and_observed_traffic(self):
        # ZAP 2.17.1 returns {site: [{stat_key: Long}]}; its Python client
        # unwraps only the outer site key. A dict or string count is not this API.
        for raw, expected in (
            ([{"stats.code.200": 4, "stats.code.429": 0}], {"200": 4, "429": 0}),
            ([{"stats.code.429": 2}], {"429": 2}),
            (None, None), ({"stats.code.200": 4}, None), ([], None), ([{}], None),
            ([{"stats.code.200": 0}], None), ([{"stats.code.200": "4"}], None),
            ([{"stats.code.200": True}], None), ([{"stats.code.200": 1.5}], None),
            ([{"stats.code.200": -1}], None), ([{"stats.code.200": None}], None),
            ([{"stats.code.200": 1}, {"stats.code.429": 1}], None),
            ([{"stats.code.200": 1, "unexpected": 2}], None),
            ([{"stats.code.999": 1}], None),
        ):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as temporary:
                hooks = load_script("zap_api_hooks")
                hooks.STATE_FILE = Path(temporary) / "state.json"
                zap = SimpleNamespace(stats=SimpleNamespace(site_stats=Mock(return_value=raw)))
                hooks.record_response_stats(zap, "http://localhost:8080")
                self.assertEqual(expected, hooks.STATE["response_code_counts"])
                self.assertEqual(expected, SUMMARY.response_counts(hooks.STATE))
                self.assertEqual(expected is not None, hooks.STATE["response_stats_error"] is None)
                zap.stats.site_stats.assert_called_once_with("http://localhost:8080", "stats.code.")

    def test_statistics_failure_preserves_alert_generation_and_actual_fail_counts(self):
        hooks = load_script("zap_api_hooks")
        zap = SimpleNamespace(pscan=SimpleNamespace(records_to_scan="0"),
                              stats=SimpleNamespace(site_stats=Mock(side_effect=RuntimeError("unavailable"))))
        with tempfile.TemporaryDirectory() as temporary:
            hooks.STATE_FILE = Path(temporary) / "state.json"
            self.assertEqual((zap, "http://localhost:8080", [], {}),
                             hooks.zap_get_alerts(zap, "http://localhost:8080", [], {}))
            hooks.pre_exit(1, 3, 120)
            self.assertEqual("unavailable", hooks.STATE["response_stats_error"])
            self.assertIsNone(hooks.STATE["response_code_counts"])
            self.assertEqual(1, hooks.STATE["fail_rules"])

    def test_disabled_statistics_prevent_an_unmeasurable_scan(self):
        hooks = load_script("zap_api_hooks")
        zap = SimpleNamespace(network=SimpleNamespace(set_connection_timeout=Mock(return_value="OK"), get_connection_timeout="10"),
                              stats=SimpleNamespace(option_in_memory_enabled="false"))
        with tempfile.TemporaryDirectory() as temporary:
            hooks.STATE_FILE = Path(temporary) / "state.json"
            with self.assertRaisesRegex(RuntimeError, "in-memory response statistics"):
                hooks.zap_started(zap, "http://localhost:8080")
            self.assertFalse(hooks.STATE["active_complete"])

    def test_native_truncation_and_unfinished_passive_analysis_cannot_complete(self):
        hooks = load_script("zap_api_hooks")
        zap = SimpleNamespace(
            ascan=SimpleNamespace(option_max_scan_duration_in_mins="5", option_max_rule_duration_in_mins="0"),
            pscan=SimpleNamespace(records_to_scan="1"),
        )
        with tempfile.TemporaryDirectory() as temporary:
            hooks.STATE_FILE = Path(temporary) / "state.json"
            with self.assertRaises(RuntimeError):
                hooks.require_unlimited_native_scan(zap)
            self.assertFalse(hooks.STATE["scan_complete"])
            with self.assertRaises(RuntimeError):
                hooks.zap_get_alerts(zap, "target", [], {})
            self.assertFalse(hooks.STATE["passive_complete"])

    def test_result_states_require_complete_reports_and_preserve_failures(self):
        complete = {
            "schemaVersion": 2, "native_scan_limit_minutes": 0, "native_rule_limit_minutes": 0,
            "request_timeout_seconds": 10, "active_complete": True, "passive_complete": True,
            "scan_complete": True, "fail_rules": 0, "warn_rules": 2, "pass_rules": 10,
            "response_code_counts": {"200": 2, "401": 5}, "response_stats_error": None,
        }
        for outcome, cancelled, state, report, expected in (
            ("success", False, complete, True, "Passed"),
            ("success", False, {**complete, "fail_rules": 1}, True, "Failed policy"),
            ("success", False, {**complete, "fail_rules": 1, "response_code_counts": {"429": 1}}, True, "Failed policy"),
            ("success", False, {**complete, "fail_rules": 1, "response_code_counts": None}, True, "Failed policy"),
            ("success", False, {**complete, "response_code_counts": {"200": 1, "429": 1}}, True, "Inconclusive"),
            ("success", False, {**complete, "response_code_counts": None}, True, "Inconclusive"),
            ("success", False, {**complete, "response_code_counts": {}}, True, "Inconclusive"),
            ("success", False, {**complete, "response_code_counts": {"200": 0}}, True, "Inconclusive"),
            ("success", False, {**complete, "response_code_counts": {"200": True}}, True, "Inconclusive"),
            ("success", False, {**complete, "response_stats_error": "unavailable"}, True, "Inconclusive"),
            ("success", False, {**complete, "schemaVersion": 1}, True, "Incomplete"),
            ("failure", False, complete, True, "Execution error"),
            ("failure", True, complete, True, "Incomplete"),
            ("skipped", False, None, False, "Skipped"),
            ("success", False, None, True, "Incomplete"),
            ("success", False, {**complete, "scan_complete": False}, True, "Incomplete"),
            ("success", False, {**complete, "native_scan_limit_minutes": 1}, True, "Incomplete"),
            ("success", False, {**complete, "native_rule_limit_minutes": False}, True, "Incomplete"),
            ("success", False, complete, False, "Report error"),
        ):
            with self.subTest(outcome=outcome, state=state, report=report):
                self.assertEqual(expected, SUMMARY.describe(outcome, cancelled, state, report)[0])

    def test_workflow_keeps_rules_and_fails_policy_or_incomplete_scans(self):
        workflow = yaml.safe_load((ROOT / ".github/workflows/zap-scan.yml").read_text())
        for job in workflow["jobs"].values():
            action = next(step for step in job["steps"] if step.get("uses", "").startswith("zaproxy/"))
            self.assertTrue(action["with"]["fail_action"])
            self.assertEqual(".zap/rules.tsv", action["with"]["rules_file_name"])
            for flag in ("-a", "-j", "-I"):
                self.assertIn(flag, action["with"]["cmd_options"].split())
            self.assertNotIn("continue-on-error", action)
        job = workflow["jobs"]["zap-api-scan"]
        action = next(step for step in job["steps"] if step.get("id") == "zap")
        self.assertLess(action["timeout-minutes"], job["timeout-minutes"])
        self.assertIn("--hook=/zap/wrk/scripts/zap_api_hooks.py", action["with"]["cmd_options"])
        summary = next(step for step in job["steps"] if "zap_api_summary.py" in step.get("run", ""))
        self.assertEqual("always()", summary["if"])
        self.assertEqual("${{ steps.zap.outcome }}", summary["env"]["ZAP_OUTCOME"])
        artifact = job["steps"][-1]
        self.assertEqual("always()", artifact["if"])
        self.assertIn("zap-api-state.json", artifact["with"]["path"])
        self.assertIn("report_json.json", artifact["with"]["path"])
        self.assertEqual(7, artifact["with"]["retention-days"])

    def test_summary_process_discloses_measured_scope_and_fails_inconclusive_traffic(self):
        complete = {
            "schemaVersion": 2, "native_scan_limit_minutes": 0, "native_rule_limit_minutes": 0,
            "request_timeout_seconds": 10, "active_complete": True, "passive_complete": True,
            "scan_complete": True, "fail_rules": 0, "warn_rules": 3, "pass_rules": 121,
            "response_stats_error": None,
        }
        for counts, fail_rules, code, status in (({"200": 2, "401": 5}, 0, 0, "Passed"),
                                                ({"200": 2, "429": 3}, 0, 1, "Inconclusive"),
                                                (None, 0, 1, "Inconclusive"),
                                                ({"429": 1}, 1, 1, "Failed policy")):
            with self.subTest(counts=counts, fail_rules=fail_rules), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                (root / "zap-api-state.json").write_text(json.dumps({**complete, "response_code_counts": counts, "fail_rules": fail_rules}))
                (root / "report_json.json").write_text(json.dumps({"site": [{"@name": "http://localhost:8080"}]}))
                (root / "report_html.html").write_text("<html>Available scanner report</html>")
                summary = root / "summary.md"
                result = subprocess.run([sys.executable, str(ROOT / "scripts/zap_api_summary.py")], cwd=root,
                                        env={**os.environ, "ZAP_OUTCOME": "success", "RUN_CANCELLED": "false",
                                             "GITHUB_STEP_SUMMARY": str(summary)}, capture_output=True, text=True, check=False)
                self.assertEqual(code, result.returncode, result.stderr)
                content = summary.read_text()
                self.assertIn(f"**Status: {status}.**", content)
                self.assertIn("10,000 requests per 60 seconds", content)
                self.assertIn("does not validate production throttle thresholds", content)
                if counts is None:
                    self.assertIn("zero throttled responses is not assumed", content)
                    self.assertNotIn("HTTP 429 responses: 0", content)
                else:
                    self.assertIn(f"Observed HTTP responses: {sum(counts.values())}", content)
                    self.assertIn(f"HTTP 429 responses: {counts.get('429', 0)}", content)
                if fail_rules:
                    self.assertIn("Rules with FAIL findings: 1", content)
                    self.assertIn("throughput coverage is inconclusive", content)


if __name__ == "__main__":
    unittest.main()
