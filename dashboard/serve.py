#!/usr/bin/env python3
"""Generate fresh FinOps report data and serve the CloudPilot Dashboard locally."""

from __future__ import annotations

import http.server
import os
import socketserver
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DASHBOARD_DIR = ROOT / "dashboard"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.cli import main as run_engine


def main() -> int:
    report_path = DASHBOARD_DIR / "data" / "report.json"
    if not report_path.exists():
        run_engine(["--mode", "demo", "--output", str(report_path)])

    port = int(os.environ.get("PORT", "8080"))
    os.chdir(DASHBOARD_DIR)

    handler = http.server.SimpleHTTPRequestHandler
    with socketserver.TCPServer(("127.0.0.1", port), handler) as httpd:
        print(f"CloudPilot Dashboard running at http://127.0.0.1:{port}")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down dashboard server.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
