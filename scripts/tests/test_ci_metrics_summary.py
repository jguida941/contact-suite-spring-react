"""Regression checks for report provenance, scope, and security counting."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ci_metrics_summary as metrics


class MetricsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.target = self.root / "target"
        self.target.mkdir()
        self.addCleanup(patch.stopall)
        patch.object(metrics, "TARGET", self.target).start()
        patch.object(metrics, "ROOT", self.root).start()
        patch.dict(os.environ, {}, clear=True).start()

    def write(self, name, content):
        path = self.target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def suite(self, directory, name="Example", tests=5, skipped=1, failures=0, errors=0):
        suite = ET.Element("testsuite", name=name, tests=str(tests), failures=str(failures),
                           errors=str(errors), skipped=str(skipped), time="1.25")
        outcomes = ["skipped"] * skipped + ["failure"] * failures + ["error"] * errors
        for index in range(tests):
            case = ET.SubElement(suite, "testcase", classname=name, name=f"case{index}", time="0.1")
            if index < len(outcomes):
                ET.SubElement(case, outcomes[index])
        return self.write(f"{directory}/TEST-{name}.xml", ET.tostring(suite, encoding="unicode"))

    def jacoco(self):
        self.write("site/jacoco/jacoco.xml", '<report><package><counter type="LINE" covered="3" missed="0"/></package><counter type="LINE" covered="8" missed="2"/></report>')

    def pit(self):
        self.write("pit-reports/mutations.xml", '<mutations><mutation status="KILLED" detected="true"/><mutation status="SURVIVED" detected="false"/><mutation status="NO_COVERAGE" detected="false"/><mutation status="TIMED_OUT" detected="true"/><mutation status="MEMORY_ERROR" detected="true"/></mutations>')

    def dependency(self):
        data = {"dependencies": [
            {"fileName": "a.jar", "vulnerabilities": [
                {"name": "CVE-2026-0001", "severity": "HIGH"},
                {"name": "CVE-2026-0002", "severity": "MEDIUM"}]},
            {"fileName": "b.jar", "vulnerabilities": [
                {"name": "CVE-2026-0001", "severity": "HIGH"}]},
            {"fileName": "c.jar"}], "scanInfo": {"engineVersion": "12"}}
        self.write("dependency-check-report.json", json.dumps(data))
        return data

    def success_reports(self):
        self.suite("surefire-reports")
        self.jacoco()
        self.pit()
        self.dependency()
        self.write("spotbugsXml.xml", "<BugCollection/>")
        os.environ.update(BUILD_OUTCOME="success", MUTATION_OUTCOME="success", DEPENDENCY_OUTCOME="success")

    def test_counts_both_test_runners_and_does_not_count_summary_xml(self):
        self.suite("surefire-reports")
        self.suite("failsafe-reports", "Integration", tests=2, skipped=0)
        self.write("failsafe-reports/failsafe-summary.xml", '<failsafe-summary completed="200"/>')
        result = metrics.load_surefire()
        self.assertEqual((result["tests"], result["executed"], result["skipped"]), (7, 6, 1))
        self.assertEqual(result["failsafe"]["executed"], 2)
        self.assertEqual(result["time"], 2.5)

    def test_required_integration_results_cannot_silently_disappear(self):
        self.suite("surefire-reports")
        os.environ["INTEGRATION_EXPECTED"] = "true"
        with self.assertRaisesRegex(metrics.ReportError, "Failsafe.*missing"):
            metrics.load_surefire()

    def test_corrupt_suite_does_not_silently_reduce_test_count(self):
        self.suite("surefire-reports")
        self.write("surefire-reports/TEST-bad.xml", "<testsuite")
        with self.assertRaises(metrics.ReportError):
            metrics.load_surefire()

    def test_duplicate_suite_is_report_error_not_double_count(self):
        path = self.suite("surefire-reports")
        self.write("surefire-reports/TEST-copy.xml", path.read_text())
        with self.assertRaisesRegex(metrics.ReportError, "Duplicate test suite"):
            metrics.load_surefire()

    def test_archived_nested_route_cases_are_counted_despite_zero_suite_counter(self):
        fixture = Path(__file__).with_name("fixtures") / "surefire_nested_routes.xml"
        self.write("surefire-reports/TEST-contactapp.config.SpaControllerTest.xml", fixture.read_text())
        result = metrics.load_surefire()
        self.assertEqual((result["tests"], result["executed"], result["skipped"]), (25, 25, 0))
        self.assertEqual((result["failures"], result["errors"]), (0, 0))

    def test_nested_execution_outcomes_override_outer_class_zero_counters(self):
        self.write("surefire-reports/TEST-Outer.xml", '''<testsuite name="Outer"
          tests="0" failures="0" errors="0" skipped="0" time="1.25">
          <testcase classname="Nested" name="passed"/>
          <testcase classname="Nested" name="failed"><failure/></testcase>
          <testcase classname="Nested" name="errored"><error/></testcase>
          <testcase classname="Nested" name="skipped"><skipped/></testcase>
        </testsuite>''')
        os.environ["BUILD_OUTCOME"] = "success"
        check = metrics.collect_checks()["tests"]
        self.assertEqual(check.state, "failed")
        self.assertEqual({key: check.data[key] for key in ("tests", "executed", "failures", "errors", "skipped")},
                         {"tests": 4, "executed": 3, "failures": 1, "errors": 1, "skipped": 1})

    def test_wrapper_counters_and_durations_do_not_duplicate_nested_executions(self):
        self.write("surefire-reports/TEST-Outer.xml", '''<testsuites tests="3">
          <testsuite name="Outer" tests="3" failures="0" errors="0" skipped="1" time="1.25">
            <testcase classname="Outer" name="direct"/>
            <testsuite name="Inner" tests="2" failures="0" errors="0" skipped="1" time="0.5">
              <testcase classname="Inner" name="passed"/>
              <testcase classname="Inner" name="skipped"><skipped/></testcase>
            </testsuite>
          </testsuite>
        </testsuites>''')
        result = metrics.load_surefire()
        self.assertEqual((result["tests"], result["executed"], result["skipped"]), (3, 2, 1))
        self.assertEqual(result["time"], 1.25)

    def test_missing_execution_records_cannot_claim_success_from_summary_counts(self):
        for count in (0, 10):
            with self.subTest(count=count):
                self.write("surefire-reports/TEST-Empty.xml", f'<testsuite name="Empty" tests="{count}" failures="0" errors="0" skipped="0" time="0"/>')
                with self.assertRaisesRegex(metrics.ReportError, "no testcase execution records"):
                    metrics.load_surefire()

    def test_conflicting_execution_outcomes_are_report_errors(self):
        path = self.suite("surefire-reports", tests=1, skipped=1)
        suite = ET.fromstring(path.read_text())
        ET.SubElement(suite.find("testcase"), "error")
        path.write_text(ET.tostring(suite, encoding="unicode"))
        with self.assertRaisesRegex(metrics.ReportError, "conflicting testcase outcomes"):
            metrics.load_surefire()

    def test_suite_counter_conflict_is_not_silently_ignored(self):
        path = self.suite("surefire-reports", tests=2, skipped=0)
        suite = ET.fromstring(path.read_text())
        suite.set("tests", "3")
        path.write_text(ET.tostring(suite, encoding="unicode"))
        with self.assertRaisesRegex(metrics.ReportError, "counts conflict with testcase"):
            metrics.load_surefire()

    def test_repeated_display_names_still_count_individual_execution_records(self):
        path = self.suite("surefire-reports", tests=2, skipped=0)
        suite = ET.fromstring(path.read_text())
        suite.findall("testcase")[1].set("name", "case0")
        path.write_text(ET.tostring(suite, encoding="unicode"))
        result = metrics.load_surefire()
        self.assertEqual((result["tests"], result["executed"]), (2, 2))

    def test_unidentified_execution_records_are_report_errors(self):
        path = self.suite("surefire-reports", tests=1, skipped=0)
        suite = ET.fromstring(path.read_text())
        del suite.find("testcase").attrib["name"]
        path.write_text(ET.tostring(suite, encoding="unicode"))
        with self.assertRaisesRegex(metrics.ReportError, "missing its class or name"):
            metrics.load_surefire()

    def test_jacoco_uses_report_total_not_first_package(self):
        self.jacoco()
        self.assertEqual(metrics.load_jacoco()["pct"], 80)
        self.write("site/jacoco/jacoco.xml", '<report><package><counter type="LINE" covered="3" missed="0"/></package></report>')
        with self.assertRaisesRegex(metrics.ReportError, "report-level LINE"):
            metrics.load_jacoco()

    def test_pit_preserves_timeout_and_error_outcomes_instead_of_calling_them_uncovered(self):
        self.pit()
        result = metrics.load_pitest()
        self.assertEqual(result["detected"], 3)
        self.assertEqual(result["pct"], 60)
        self.assertEqual(result["no_coverage"], 1)
        self.assertEqual(result["statuses"]["TIMED_OUT"], 1)
        self.assertEqual(result["statuses"]["MEMORY_ERROR"], 1)

    def test_security_units_distinguish_dependencies_advisories_and_matches(self):
        self.dependency()
        result = metrics.load_dependency_check()
        self.assertEqual(result["dependencies"], 3)
        self.assertEqual(result["vulnerable_dependencies"], 2)
        self.assertEqual(result["unique_advisories"], 2)
        self.assertEqual(result["vulnerabilities"], 3)
        self.assertEqual(result["severity"]["HIGH"], 2)

    def test_repeated_advisory_on_same_dependency_is_one_match(self):
        data = self.dependency()
        data["dependencies"][0]["vulnerabilities"].append({"name": "CVE-2026-0001", "severity": "CRITICAL"})
        self.write("dependency-check-report.json", json.dumps(data))
        result = metrics.load_dependency_check()
        self.assertEqual(result["vulnerabilities"], 3)
        self.assertEqual(result["severity"]["CRITICAL"], 1)

    def test_incomplete_and_malformed_security_reports_are_errors(self):
        self.write("dependency-check-report.json", '{"unexpected": []}')
        with self.assertRaises(metrics.ReportError):
            metrics.load_dependency_check()
        data = self.dependency()
        data["scanInfo"]["analysisExceptions"] = [{"message": "feed failed"}]
        self.write("dependency-check-report.json", json.dumps(data))
        with self.assertRaisesRegex(metrics.ReportError, "incomplete"):
            metrics.load_dependency_check()

    def test_explicit_skip_ignores_leftover_report_and_explains_reason(self):
        self.pit()
        check = metrics.observe(metrics.load_pitest, "skipped", "Runs once on Ubuntu / JDK 21.", "PIT")
        self.assertEqual(check.state, "skipped")
        self.assertIsNone(check.data)
        self.assertIn("Ubuntu", check.reason)
        self.assertEqual(metrics.observe(metrics.load_pitest, "skipped", "", "PIT").state, "error")

    def test_report_never_overrides_failed_gate(self):
        self.pit()
        check = metrics.observe(metrics.load_pitest, "failure", "Not run because prerequisites failed.", "PIT")
        self.assertEqual(check.state, "failed")
        self.assertEqual(check.data["total"], 5)
        self.assertNotIn("Not run", check.reason)
        self.assertIn("workflow step failed", check.reason)

    def test_missing_required_report_is_error_not_skipped_or_zero(self):
        check = metrics.observe(metrics.load_dependency_check, "success", "", "Dependency-Check")
        self.assertEqual(check.state, "error")
        self.assertIsNone(check.data)
        checks = metrics.collect_checks()
        payload = metrics._dashboard_data(checks)
        self.assertIsNone(payload["dependencyCheck"])
        self.assertEqual(payload["checks"]["dependencyCheck"]["state"], "unavailable")
        self.assertNotIn("timeline", payload)

    def test_report_without_workflow_outcome_does_not_claim_gate_passed(self):
        self.pit()
        self.assertEqual(metrics.observe(metrics.load_pitest, "", "", "PIT").state, "reported")

    def test_summary_explains_scope_and_counts_only_executed_tests(self):
        self.success_reports()
        os.environ.update(TEST_SCOPE="portable-h2", TEST_SCOPE_REASON="Container suites are excluded on Windows.")
        summary = metrics.render_summary(metrics.collect_checks())
        self.assertIn("4 executed", summary)
        self.assertIn("Container suites are excluded", summary)
        self.assertIn("2 distinct advisory IDs; 3 dependency/advisory matches", summary)
        self.assertIn("not job wall time", summary)
        self.assertIn("Summed report suite time", summary)
        self.assertNotIn("likely", summary)
        self.assertNotIn("probably", summary)

    def test_main_fails_closed_and_badge_does_not_turn_missing_scan_green(self):
        self.success_reports()
        (self.target / "dependency-check-report.json").unlink()
        summary = self.root / "summary.md"
        badges = self.root / "badges"
        os.environ.update(GITHUB_STEP_SUMMARY=str(summary), UPDATE_BADGES="true", BADGE_OUTPUT_DIR=str(badges))
        self.assertEqual(metrics.main(), 1)
        self.assertIn("Report error", summary.read_text())
        payload = json.loads((badges / "dependency.json").read_text())
        self.assertEqual(payload["message"], "report error")
        self.assertEqual(payload["color"], "DC2626")
        dashboard = json.loads((self.target / "site/qa-dashboard/metrics.json").read_text())
        self.assertIsNone(dashboard["dependencyCheck"])


if __name__ == "__main__":
    unittest.main()
