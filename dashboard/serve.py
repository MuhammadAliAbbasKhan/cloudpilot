#!/usr/bin/env python3
"""Serve the CloudPilot Live FinOps Dashboard with an interactive /api/refresh AWS sync endpoint."""

from __future__ import annotations

import http.server
import json
import os
import socketserver
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DASHBOARD_DIR = ROOT / "dashboard"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.collectors import collect_live_inventory
from engine.recommenders import build_report

DEFAULT_PROFILE = os.environ.get("AWS_PROFILE", "cloudpilot")
DEFAULT_REGION = os.environ.get("AWS_DEFAULT_REGION", "eu-north-1")
DEFAULT_ROLE_ARN = os.environ.get(
    "CLOUDPILOT_FINOPS_ROLE_ARN",
    "arn:aws:iam::579888123281:role/cloudpilot-finops-engine-role",
)


def refresh_live_report() -> dict:
    inventory = collect_live_inventory(
        region=DEFAULT_REGION,
        profile=DEFAULT_PROFILE,
        role_arn=DEFAULT_ROLE_ARN,
    )
    report = build_report(inventory).to_dict()
    report_path = DASHBOARD_DIR / "data" / "report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


class ReusableThreadingTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True


class CloudPilotHandler(http.server.SimpleHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802
        if self.path.split("?")[0] == "/api/refresh":
            try:
                data = refresh_live_report()
                payload = json.dumps(data).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            except Exception as exc:  # noqa: BLE001
                err = str(exc).encode("utf-8")
                self.send_response(500)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", str(len(err)))
                self.end_headers()
                self.wfile.write(err)
            return
        self.send_error(404, "Endpoint not found")


def main() -> int:
    report_path = DASHBOARD_DIR / "data" / "report.json"
    if not report_path.exists():
        print("Collecting initial live AWS telemetry...")
        refresh_live_report()

    port = int(os.environ.get("PORT", "8080"))
    os.chdir(DASHBOARD_DIR)

    with ReusableThreadingTCPServer(("127.0.0.1", port), CloudPilotHandler) as httpd:
        print(f"CloudPilot LIVE FinOps Dashboard running at http://127.0.0.1:{port}")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down dashboard server.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
