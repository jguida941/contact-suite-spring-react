"""Exercise the downloaded artifact's report links over a real loopback server."""

import importlib.util
import os
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.parse import urljoin
from urllib.request import urlopen


SCRIPT = Path(__file__).resolve().parents[1] / "serve_quality_dashboard.py"
SPEC = importlib.util.spec_from_file_location("dashboard_preview", SCRIPT)
preview = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(preview)


class DashboardServerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "artifact"
        self.site = self.root / "site"
        self.files = {
            "site/qa-dashboard/index.html": "dashboard",
            "site/qa-dashboard/metrics.json": '{"schemaVersion":2}',
            "site/jacoco/index.html": "coverage report",
            "spotbugs.html": "static analysis report",
            "dependency-check-report.html": "dependency report",
            "pit-reports/index.html": "mutation report",
        }
        for name, body in self.files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")

    def test_dashboard_metrics_and_each_existing_report_link_resolve_over_http(self):
        original_cwd = os.getcwd()
        server, dashboard_url = preview.create_server(self.site, 0)
        self.assertEqual("127.0.0.1", server.server_address[0])
        self.assertGreater(server.server_address[1], 0)
        self.assertEqual(original_cwd, os.getcwd())
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            for relative, artifact_path in {
                "index.html": "site/qa-dashboard/index.html",
                "metrics.json": "site/qa-dashboard/metrics.json",
                "../jacoco/index.html": "site/jacoco/index.html",
                "../../spotbugs.html": "spotbugs.html",
                "../../dependency-check-report.html": "dependency-check-report.html",
                "../../pit-reports/index.html": "pit-reports/index.html",
            }.items():
                with self.subTest(relative=relative):
                    with urlopen(urljoin(dashboard_url, relative), timeout=5) as response:
                        self.assertEqual(200, response.status)
                        self.assertEqual(self.files[artifact_path], response.read().decode())
            # Serving the common report root must not expose its parent directory.
            (self.root.parent / "outside.txt").write_text("outside artifact", encoding="utf-8")
            with self.assertRaises(HTTPError) as caught:
                urlopen(urljoin(dashboard_url, "../../../outside.txt"), timeout=5)
            self.assertEqual(404, caught.exception.code)
            caught.exception.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_packaged_helper_detects_its_own_site_directory(self):
        copy = self.site / SCRIPT.name
        shutil.copyfile(SCRIPT, copy)
        spec = importlib.util.spec_from_file_location("packaged_dashboard_preview", copy)
        packaged = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(packaged)
        self.assertEqual(self.site, packaged.DEFAULT_SITE)
        server, url = packaged.create_server(packaged.DEFAULT_SITE, 0)
        with server:
            self.assertTrue(url.endswith("/site/qa-dashboard/index.html"))

    def test_missing_dashboard_does_not_start_an_unrelated_directory_server(self):
        with self.assertRaises(FileNotFoundError):
            preview.create_server(self.root / "missing", 0)


if __name__ == "__main__":
    unittest.main()
