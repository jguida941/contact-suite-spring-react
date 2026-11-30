"""Regression controls for the workflow's failure and publication boundaries."""

import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[2]


class WorkflowLoader(yaml.SafeLoader):
    """Reject duplicate YAML keys and retain YAML 1.2's literal `on` key."""


WorkflowLoader.yaml_implicit_resolvers = {
    key: [(tag, regex) for tag, regex in resolvers if tag != "tag:yaml.org,2002:bool"]
    for key, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
WorkflowLoader.add_implicit_resolver(
    "tag:yaml.org,2002:bool", re.compile(r"^(?:true|false|True|False|TRUE|FALSE)$"), list("tTfF")
)


def unique_mapping(loader, node, deep=False):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in result:
            raise ValueError(f"Duplicate YAML key: {key}")
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


WorkflowLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping)


def load_workflow(name):
    return yaml.load((ROOT / ".github/workflows" / name).read_text(), Loader=WorkflowLoader)


class WorkflowContractTests(unittest.TestCase):
    def setUp(self):
        self.workflow = load_workflow("java-ci.yml")
        self.jobs = self.workflow["jobs"]
        self.build = self.jobs["build-test"]
        self.steps = {step.get("id"): step for step in self.build["steps"] if step.get("id")}

    def test_workflows_have_unique_keys(self):
        for path in (ROOT / ".github/workflows").glob("*.yml"):
            with self.subTest(path=path):
                workflow = load_workflow(path.name)
                self.assertIn("on", workflow)
                self.assertIn("jobs", workflow)

    def run_failed_maven(self, script, runner_os="Linux"):
        """Execute the real workflow body with Maven failing, then count invocations."""
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary)
            maven = work / "mvn"
            maven.write_text('#!/bin/bash\necho "$*" >> "$CALLS"\nexit 37\n')
            maven.chmod(0o755)
            env = {**os.environ, "PATH": f"{work}:{os.environ['PATH']}", "CALLS": str(work / "calls"), "RUNNER_OS": runner_os}
            result = subprocess.run(
                ["bash", "--noprofile", "--norc", "-e", "-o", "pipefail", "-c", script],
                cwd=work, env=env, capture_output=True, text=True, check=False,
            )
            calls = (work / "calls").read_text().splitlines()
        return result, calls

    def test_failed_build_is_not_retried_with_weaker_gates(self):
        for runner_os in ("Linux", "Windows"):
            with self.subTest(runner_os=runner_os):
                result, calls = self.run_failed_maven(self.steps["build"]["run"], runner_os)
                self.assertEqual(37, result.returncode)
                self.assertEqual(1, len(calls))
                self.assertIn("clean verify", calls[0])
                if runner_os == "Windows":
                    self.assertIn("-DskipTestcontainersTests=true", calls[0])
                    self.assertIn("-DskipITs=true", calls[0])
                else:
                    self.assertIn("-DskipITs=false", calls[0])
                    self.assertNotIn("-DskipTestcontainersTests=true", calls[0])

    def test_failed_mutation_or_dependency_gate_stays_failed(self):
        for name in ("mutation", "dependency"):
            with self.subTest(step=name):
                step = self.steps[name]
                result, calls = self.run_failed_maven(step["run"])
                self.assertEqual(37, result.returncode)
                self.assertEqual(1, len(calls))
                self.assertNotIn("continue-on-error", step)
                self.assertIn("!cancelled()", step["if"])
                self.assertIn("steps.build.outcome == 'success'", step["if"])
                self.assertNotIn("steps.mutation.outcome", step["if"])
                self.assertNotIn("eval", step["run"])
                self.assertNotIn("NVD_API_KEY", step["run"])

    def test_matrix_checks_share_one_explicit_canonical_owner(self):
        for name in ("mutation", "dependency"):
            self.assertIn("env.CANONICAL_QA == 'true'", self.steps[name]["if"])
        self.assertNotIn("mutation-test", self.jobs)
        for job in self.jobs.values():
            self.assertNotEqual("self-hosted", job.get("runs-on"))

    def test_summary_receives_outcomes_and_declared_scopes(self):
        env = self.steps["summary"]["env"]
        for name in ("BUILD_OUTCOME", "MUTATION_OUTCOME", "MUTATION_REASON", "DEPENDENCY_OUTCOME", "DEPENDENCY_REASON", "TEST_SCOPE", "TEST_SCOPE_REASON", "INTEGRATION_EXPECTED"):
            self.assertIn(name, env)
        self.assertEqual("always()", self.steps["summary"]["if"])
        self.assertIn("steps.mutation.outcome", env["MUTATION_OUTCOME"])
        self.assertIn("steps.dependency.outcome", env["DEPENDENCY_OUTCOME"])
        self.assertIn("full-postgres", env["TEST_SCOPE"])
        self.assertIn("portable-h2", env["TEST_SCOPE"])

    def test_missing_nvd_key_cannot_be_a_green_security_result(self):
        credential_step = self.steps["dependency-credentials"]
        self.assertNotIn("env.NVD_API_KEY == ''", credential_step["if"])
        self.assertIn("env.CANONICAL_QA == 'true'", credential_step["if"])
        result = subprocess.run(["bash", "-e", "-c", credential_step["run"]], env={**os.environ, "NVD_API_KEY": ""}, capture_output=True, check=False)
        self.assertNotEqual(0, result.returncode)
        result = subprocess.run(["bash", "-e", "-c", credential_step["run"]], env={**os.environ, "NVD_API_KEY": "test-key-never-printed"}, capture_output=True, check=False)
        self.assertEqual(0, result.returncode)
        self.assertNotIn(b"test-key-never-printed", result.stdout + result.stderr)
        self.assertIn("env.NVD_API_KEY != ''", self.steps["dependency"]["if"])
        self.assertIn("publication is blocked", self.steps["summary"]["env"]["DEPENDENCY_REASON"])

    def test_badges_wait_for_every_required_gate_and_still_current_revision(self):
        job = self.jobs["publish-badges"]
        self.assertEqual({"build-test", "frontend-security", "report-tests"}, set(job["needs"]))
        self.assertIn("github.event_name == 'push'", job["if"])
        self.assertEqual("read", self.workflow["permissions"]["contents"])
        self.assertEqual("write", job["permissions"]["contents"])
        self.assertNotIn("permissions", self.build)
        script = job["steps"][-1]["run"]
        self.assertIn('"$(git rev-parse FETCH_HEAD)" != "$TESTED_SHA"', script)
        self.assertNotIn("--force", script)
        self.assertNotIn("|| exit 0", script)

    def test_dependency_cache_reuses_only_engine_scoped_advisories_before_required_scan(self):
        cache = self.steps["dependency-cache"]
        self.assertEqual("actions/cache@v5", cache["uses"])
        self.assertEqual(self.steps["dependency"]["if"], cache["if"])
        self.assertEqual(".owasp-cache", cache["with"]["path"])
        self.assertEqual(
            "dependency-check-13-${{ runner.os }}-${{ github.run_id }}-${{ github.run_attempt }}",
            cache["with"]["key"],
        )
        self.assertEqual("dependency-check-13-${{ runner.os }}-", cache["with"]["restore-keys"].strip())
        steps = self.build["steps"]
        self.assertLess(steps.index(self.steps["build"]), steps.index(cache))
        self.assertLess(steps.index(cache), steps.index(self.steps["dependency"]))
        scan = self.steps["dependency"]["run"]
        self.assertIn("-Ddependency.check.skip=false", scan)
        self.assertNotIn("autoUpdate=false", scan)
        self.assertNotIn("nvdValidForHours=", scan)

    def test_frontend_audits_cover_both_complete_lockfiles(self):
        job = self.jobs["frontend-security"]
        self.assertEqual({"contact-app", "qa-dashboard"}, set(job["strategy"]["matrix"]["app"]))
        scripts = [step.get("run", "") for step in job["steps"]]
        self.assertIn("npm audit --audit-level=low", scripts)
        self.assertIn("npm run build", scripts)
        self.assertIn("npm run test:run -- --maxWorkers=2", scripts)
        self.assertFalse(any("--omit=dev" in script for script in scripts))

    def test_expensive_container_checks_are_explicit_and_no_gates_are_repeated(self):
        for name in ("container-test", "docker-build"):
            condition = self.jobs[name]["if"]
            self.assertIn("inputs.full_validation", condition)
            self.assertIn("github.event_name == 'release'", condition)
        script = next(step["run"] for step in self.jobs["container-test"]["steps"] if step.get("run"))
        self.assertNotIn("if !", script)
        self.assertIn("-Dpit.skip=true", script)
        self.assertIn("-Ddependency.check.skip=true", script)

    def test_hub_uses_same_gates_instead_of_an_advisory_template(self):
        hub = load_workflow("java-ci-dispatch.yml")
        self.assertEqual("./.github/workflows/java-ci.yml", hub["jobs"]["java-ci"]["uses"])
        self.assertIn("workflow_call", self.workflow["on"])
        self.assertEqual({"full_validation"}, set(hub["on"]["workflow_dispatch"]["inputs"]))

    def test_claude_review_requires_manual_dispatch_and_a_validated_pr_number(self):
        workflow = load_workflow("claude-code-review.yml")
        self.assertEqual({"workflow_dispatch"}, set(workflow["on"]))
        self.assertTrue(workflow["on"]["workflow_dispatch"]["inputs"]["pull_request_number"]["required"])
        steps = {step.get("id"): step for step in workflow["jobs"]["claude-review"]["steps"] if step.get("id")}
        self.assertIn("steps.requested-pr.outputs.number", steps["claude-review"]["with"]["prompt"])
        self.assertNotIn("github.event.pull_request.number", steps["claude-review"]["with"]["prompt"])
        for number in ("37", "", "0", "001", "-1", "1.5", "1; touch injected"):
            with self.subTest(number=number), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                command = root / "gh"
                command.write_text('#!/bin/bash\nprintf "%s\\n" "$@" > "$CALLS"\necho 37\n')
                command.chmod(0o755)
                output = root / "output"
                result = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", steps["requested-pr"]["run"]], cwd=root,
                                        env={**os.environ, "PATH": f"{root}:{os.environ['PATH']}", "PR_NUMBER": number,
                                             "GH_REPO": "owner/repo", "CALLS": str(root / "calls"), "GITHUB_OUTPUT": str(output)},
                                        capture_output=True, text=True, check=False)
                if number == "37":
                    self.assertEqual(0, result.returncode)
                    self.assertEqual("number=37\n", output.read_text())
                    self.assertIn("37", (root / "calls").read_text().splitlines())
                else:
                    self.assertNotEqual(0, result.returncode)
                    self.assertFalse((root / "calls").exists())
                    self.assertFalse(output.exists())

    def test_postgres_service_is_ephemeral_loopback_and_linux_only(self):
        service = self.build["services"]["postgres"]
        self.assertEqual("${{ matrix.os == 'ubuntu-latest' && 'postgres:16' || '' }}", service["image"])
        self.assertEqual(["127.0.0.1::5432"], service["ports"])
        self.assertNotIn("volumes", service)
        self.assertEqual("contactapp_test", service["env"]["POSTGRES_DB"])
        self.assertEqual("contactapp_test", service["env"]["POSTGRES_USER"])
        self.assertEqual("ci-test-only-postgres", service["env"]["POSTGRES_PASSWORD"])
        self.assertIn("pg_isready -U contactapp_test -d contactapp_test", service["options"])
        setup = self.steps["postgres"]
        self.assertEqual("matrix.os == 'ubuntu-latest'", setup["if"])
        self.assertEqual("${{ job.services.postgres.ports['5432'] }}", setup["env"]["TEST_POSTGRES_PORT"])
        steps = self.build["steps"]
        self.assertLess(steps.index(setup), steps.index(self.steps["build"]))
        self.assertLess(steps.index(setup), steps.index(self.steps["mutation"]))
        self.assertNotIn("docker stop", "\n".join(step.get("run", "") for step in steps))

    def test_postgres_connection_configuration_persists_for_later_jvms(self):
        script = self.steps["postgres"]["run"]
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "job-env"
            result = subprocess.run(
                ["bash", "-e", "-o", "pipefail", "-c", script],
                env={**os.environ, "TEST_POSTGRES_PORT": "49152", "GITHUB_ENV": str(output)},
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual({
                "TEST_POSTGRES_URL": "jdbc:postgresql://127.0.0.1:49152/contactapp_test",
                "TEST_POSTGRES_USER": "contactapp_test",
                "TEST_POSTGRES_PASSWORD": "ci-test-only-postgres",
            }, dict(line.split("=", 1) for line in output.read_text().splitlines()))

    def test_missing_or_invalid_postgres_port_cannot_silently_run_full_tests(self):
        script = self.steps["postgres"]["run"]
        for port in ("", "not-a-port", "0", "65536"):
            with self.subTest(port=port), tempfile.TemporaryDirectory() as temporary:
                output = Path(temporary) / "job-env"
                result = subprocess.run(
                    ["bash", "-e", "-o", "pipefail", "-c", script],
                    env={**os.environ, "TEST_POSTGRES_PORT": port, "GITHUB_ENV": str(output)},
                    capture_output=True, text=True, check=False,
                )
                self.assertNotEqual(0, result.returncode)
                self.assertFalse(output.exists())

    def test_only_full_scope_uploads_repository_coverage(self):
        upload = next(step for step in self.build["steps"] if step.get("uses", "").startswith("codecov/"))
        self.assertIn("env.CANONICAL_QA == 'true'", upload["if"])
        self.assertEqual("full-postgres-jdk21", upload["with"]["flags"])


if __name__ == "__main__":
    unittest.main()
