#!/usr/bin/env python3
"""Preview a quality artifact on loopback, including its linked tool reports.

From a source checkout:
    python scripts/serve_quality_dashboard.py
From an extracted quality-reports artifact:
    python site/serve_quality_dashboard.py --path site
"""

from __future__ import annotations

import argparse
from functools import partial
import http.server
import sys
import threading
import webbrowser
from pathlib import Path
from urllib.parse import quote


SCRIPT_DIR = Path(__file__).resolve().parent
# The generated artifact places this helper alongside qa-dashboard/ in site/.
DEFAULT_SITE = SCRIPT_DIR if (SCRIPT_DIR / "qa-dashboard").is_dir() else SCRIPT_DIR.parent / "target" / "site"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Serve a QA dashboard and its linked reports on 127.0.0.1.")
    parser.add_argument(
        "--path",
        type=Path,
        default=DEFAULT_SITE,
        help="Path to the artifact's site directory (default: %(default)s)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=0,
        help="Loopback port to bind; 0 lets the operating system select an available port.",
    )
    return parser.parse_args()


def create_server(site_dir: Path, port: int) -> tuple[http.server.ThreadingHTTPServer, str]:
    """Serve the common artifact root so sibling reports resolve correctly."""
    site_dir = site_dir.resolve()
    dashboard = site_dir / "qa-dashboard" / "index.html"
    if not dashboard.is_file():
        raise FileNotFoundError(f"QA dashboard {dashboard} does not exist; build or extract the quality reports first")
    # JaCoCo is under site/, while PIT, SpotBugs, and Dependency-Check are
    # siblings of site/. Serving only site/ would make those report links 404.
    report_root = site_dir.parent
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(report_root))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    actual_port = server.server_address[1]
    dashboard_path = quote(dashboard.relative_to(report_root).as_posix())
    return server, f"http://127.0.0.1:{actual_port}/{dashboard_path}"


def serve_dashboard(site_dir: Path, port: int) -> None:
    server, url = create_server(site_dir, port)
    with server:
        print(f"Serving quality reports at {url}")
        print("Bound to 127.0.0.1 only. Press Ctrl+C to stop.")
        threading.Thread(target=lambda: webbrowser.open(url), daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down server...")


def main() -> int:
    args = parse_args()
    try:
        serve_dashboard(args.path, args.port)
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
