"""Verify the full-scan completion boundary without replacing the ZAP scanner."""

import contextlib
from importlib.machinery import SourceFileLoader
import importlib.util
import io
import json
import logging
from pathlib import Path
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
            zap.network.set_connection_timeout.assert_called_once_with(10)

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
            "schemaVersion": 1, "native_scan_limit_minutes": 0, "native_rule_limit_minutes": 0,
            "request_timeout_seconds": 10, "active_complete": True, "passive_complete": True,
            "scan_complete": True, "fail_rules": 0, "warn_rules": 2, "pass_rules": 10,
        }
        for outcome, cancelled, state, report, expected in (
            ("success", False, complete, True, "Passed"),
            ("success", False, {**complete, "fail_rules": 1}, True, "Failed policy"),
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


if __name__ == "__main__":
    unittest.main()
