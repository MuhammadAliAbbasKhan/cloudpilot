#!/usr/bin/env python3
"""Multi-account CloudPilot Live FinOps & GreenOps Dashboard Server.

Zero hardcoded account IDs or secrets:
- GET  /api/profiles  -> dynamically discovers local AWS CLI profiles + regions
- GET  /api/history   -> returns chronological SQLite scan snapshots for trend charts
- POST /api/connect   -> connects ANY AWS account (profile OR in-memory session keys) & scans live
- POST /api/refresh   -> re-scans the active AWS account (single-region or all-regions)
- POST /api/audit     -> runs live Policy-as-Code + terraform fmt + live Terraform drift check
- POST /api/notify    -> previews or sends formatted Slack/Discord FinOps webhook alerts
"""

from __future__ import annotations

import http.server
import json
import os
import socketserver
import sys
import threading
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DASHBOARD_DIR = ROOT / "dashboard"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.analyzers.policy_runner import run_policy_and_drift_audit
from engine.collectors import collect_live_inventory, list_aws_profiles
from engine.recommenders import build_report
from engine.utils.greenops import REGION_CARBON_PROFILE
from engine.utils.history import get_history, record_snapshot
from engine.utils.notifier import build_alert_payload, detect_webhook_provider, send_webhook_alert

_STATE_LOCK = threading.Lock()
_ACTIVE_CONNECTION: dict[str, Any] = {
    "auth_method": "profile",
    "profile": os.environ.get("AWS_PROFILE") or None,
    "region": os.environ.get("AWS_DEFAULT_REGION", "eu-north-1"),
    "role_arn": os.environ.get("CLOUDPILOT_FINOPS_ROLE_ARN") or "",
    "auto_assume_role": True,
    "scan_all_regions": False,
    # Ephemeral in-memory session keys (never persisted to disk or Git)
    "access_key_id": None,
    "secret_access_key": None,
    "session_token": None,
}


def _resolve_initial_profile() -> str | None:
    if _ACTIVE_CONNECTION["profile"]:
        return _ACTIVE_CONNECTION["profile"]
    profiles = list_aws_profiles()
    if not profiles:
        return None
    if "cloudpilot" in profiles:
        return "cloudpilot"
    return profiles[0]


def _load_latest_report() -> dict[str, Any] | None:
    report_path = DASHBOARD_DIR / "data" / "report.json"
    if not report_path.exists():
        return None
    return json.loads(report_path.read_text(encoding="utf-8"))


def scan_active_account(scan_all_regions_override: bool | None = None) -> dict[str, Any]:
    with _STATE_LOCK:
        cfg = dict(_ACTIVE_CONNECTION)

    profile = cfg["profile"] if cfg["auth_method"] == "profile" else None
    if cfg["auth_method"] == "profile" and not profile:
        profile = _resolve_initial_profile()
        with _STATE_LOCK:
            _ACTIVE_CONNECTION["profile"] = profile

    scan_all = (
        bool(scan_all_regions_override)
        if scan_all_regions_override is not None
        else bool(cfg.get("scan_all_regions", False))
    )

    inventory = collect_live_inventory(
        region=cfg["region"] or "eu-north-1",
        profile=profile,
        role_arn=cfg["role_arn"] or None,
        auto_assume_role=bool(cfg.get("auto_assume_role", True)),
        access_key_id=cfg["access_key_id"] if cfg["auth_method"] == "keys" else None,
        secret_access_key=cfg["secret_access_key"] if cfg["auth_method"] == "keys" else None,
        session_token=cfg["session_token"] if cfg["auth_method"] == "keys" else None,
        scan_all_regions=scan_all,
    )
    report = build_report(inventory).to_dict()

    report_path = DASHBOARD_DIR / "data" / "report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    record_snapshot(report)
    return report


class ReusableThreadingTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True


class CloudPilotHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("directory", str(DASHBOARD_DIR))
        super().__init__(*args, **kwargs)

    def _send_json(self, status: int, data: Any) -> None:
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?")[0]
        if path == "/api/profiles":
            profiles = list_aws_profiles()
            with _STATE_LOCK:
                active_prof = _ACTIVE_CONNECTION["profile"]
                active = {
                    "auth_method": _ACTIVE_CONNECTION["auth_method"],
                    "profile": active_prof or ("cloudpilot" if "cloudpilot" in profiles else (profiles[0] if profiles else "")),
                    "region": _ACTIVE_CONNECTION["region"],
                    "role_arn": _ACTIVE_CONNECTION["role_arn"],
                    "auto_assume_role": _ACTIVE_CONNECTION["auto_assume_role"],
                    "scan_all_regions": _ACTIVE_CONNECTION["scan_all_regions"],
                }
            regions = [{"code": code, **meta} for code, meta in REGION_CARBON_PROFILE.items()]
            self._send_json(200, {"profiles": profiles, "regions": regions, "active": active})
            return

        if path == "/api/history":
            latest = _load_latest_report()
            acct = latest.get("account_id") if latest else None
            self._send_json(200, {"account_id": acct, "snapshots": get_history(account_id=acct, limit=30)})
            return

        super().do_GET()

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?")[0]
        content_len = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(content_len).decode("utf-8") if content_len > 0 else "{}"

        if path == "/api/connect":
            try:
                body = json.loads(raw_body or "{}")
                auth_method = body.get("auth_method", "profile")
                region = str(body.get("region") or "eu-north-1").strip()
                role_arn = str(body.get("role_arn") or "").strip()
                auto_assume = bool(body.get("auto_assume_role", True))
                scan_all = bool(body.get("scan_all_regions", False))

                if auth_method == "keys":
                    ak = str(body.get("access_key_id") or "").strip()
                    sk = str(body.get("secret_access_key") or "").strip()
                    st = str(body.get("session_token") or "").strip() or None
                    if not ak or not sk:
                        self._send_json(400, {"error": "Access Key ID and Secret Access Key are required."})
                        return
                    with _STATE_LOCK:
                        _ACTIVE_CONNECTION.update(
                            {
                                "auth_method": "keys",
                                "profile": None,
                                "region": region,
                                "role_arn": role_arn,
                                "auto_assume_role": auto_assume,
                                "scan_all_regions": scan_all,
                                "access_key_id": ak,
                                "secret_access_key": sk,
                                "session_token": st,
                            }
                        )
                else:
                    profile = str(body.get("profile") or "").strip() or None
                    with _STATE_LOCK:
                        _ACTIVE_CONNECTION.update(
                            {
                                "auth_method": "profile",
                                "profile": profile,
                                "region": region,
                                "role_arn": role_arn,
                                "auto_assume_role": auto_assume,
                                "scan_all_regions": scan_all,
                                "access_key_id": None,
                                "secret_access_key": None,
                                "session_token": None,
                            }
                        )

                data = scan_active_account()
                self._send_json(200, data)
            except Exception as exc:  # noqa: BLE001
                self._send_json(400, {"error": str(exc)})
            return

        if path == "/api/refresh":
            try:
                body = json.loads(raw_body or "{}")
                scan_all = body.get("scan_all_regions")
                if scan_all is not None:
                    with _STATE_LOCK:
                        _ACTIVE_CONNECTION["scan_all_regions"] = bool(scan_all)
                data = scan_active_account(scan_all_regions_override=scan_all)
                self._send_json(200, data)
            except Exception as exc:  # noqa: BLE001
                self._send_json(500, {"error": str(exc)})
            return

        if path == "/api/audit":
            try:
                body = json.loads(raw_body or "{}")
                check_drift = bool(body.get("check_live_drift", True))
                prof = None
                if check_drift:
                    with _STATE_LOCK:
                        prof = _ACTIVE_CONNECTION.get("profile")
                    if not prof:
                        prof = _resolve_initial_profile()
                result = run_policy_and_drift_audit(check_live_drift=check_drift, profile=prof)
                self._send_json(200, result)
            except Exception as exc:  # noqa: BLE001
                self._send_json(500, {"error": str(exc)})
            return

        if path == "/api/notify":
            try:
                body = json.loads(raw_body or "{}")
                report = _load_latest_report()
                if not report:
                    self._send_json(400, {"error": "No live report found yet. Run Sync Live first."})
                    return
                webhook_url = str(body.get("webhook_url") or "").strip()
                preview_only = bool(body.get("preview_only", False))
                provider = body.get("provider") or (
                    detect_webhook_provider(webhook_url) if webhook_url else "slack"
                )
                if preview_only:
                    payload = build_alert_payload(report, provider=provider)
                    self._send_json(200, {"preview": True, "provider": provider, "payload": payload})
                    return
                if not webhook_url:
                    self._send_json(400, {"error": "Please enter a Slack or Discord webhook URL."})
                    return
                result = send_webhook_alert(webhook_url, report)
                self._send_json(200, result)
            except Exception as exc:  # noqa: BLE001
                self._send_json(400, {"error": str(exc)})
            return

        self.send_error(404, "Endpoint not found")


def main() -> int:
    port = int(os.environ.get("PORT", "8080"))
    report_path = DASHBOARD_DIR / "data" / "report.json"

    if not report_path.exists():
        print("Discovering local AWS profile and scanning live account...")
        try:
            scan_active_account()
        except Exception as exc:  # noqa: BLE001
            print(f"Initial live scan deferred (connect an AWS account in the UI): {exc}")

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
