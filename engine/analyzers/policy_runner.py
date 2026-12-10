"""Live Policy-as-Code & Terraform Drift audit runner for CLI and Dashboard API."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from engine.analyzers.drift_analyzer import detect_terraform_drift

ROOT = Path(__file__).resolve().parents[2]
INFRA_DIR = ROOT / "infrastructure"
POLICY_SCRIPT = INFRA_DIR / "policy" / "check_policies.py"


def _load_policy_scanner() -> Any:
    spec = importlib.util.spec_from_file_location("cloudpilot_policy_check", POLICY_SCRIPT)
    if not spec or not spec.loader:
        raise RuntimeError(f"Could not load policy scanner at {POLICY_SCRIPT}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_policy_and_drift_audit(
    check_live_drift: bool = True,
    profile: str | None = None,
) -> dict[str, Any]:
    """Execute static Policy-as-Code checks, terraform fmt, and optional live lab drift check."""
    scanner = _load_policy_scanner()
    violations: list[str] = scanner.scan_infrastructure(INFRA_DIR)

    # Check Terraform formatting (gracefully skip if terraform CLI is not installed)
    tf_bin = shutil.which("terraform")
    if tf_bin:
        fmt_proc = subprocess.run(
            [tf_bin, "fmt", "-check", "-recursive", str(INFRA_DIR)],
            capture_output=True,
            text=True,
            check=False,
        )
        fmt_passed = fmt_proc.returncode == 0
        fmt_label = "Terraform HCL Formatting (terraform fmt)"
    else:
        fmt_passed = True
        fmt_label = "Terraform HCL Formatting (skipped — terraform CLI not installed)"

    def _rule_ok(keyword: str) -> bool:
        return not any(keyword in v for v in violations)

    checks = [
        {"rule": "Zero Hardcoded AWS Keys", "category": "Security", "passed": _rule_ok("[SECRET]")},
        {"rule": "EC2 IMDSv2 Required (http_tokens = required)", "category": "Security", "passed": _rule_ok("IMDSv2")},
        {"rule": "Encrypted EBS & gp3 FinOps Standard", "category": "FinOps + Security", "passed": _rule_ok("encrypted") and _rule_ok("gp2")},
        {"rule": "No World-Open SSH (0.0.0.0/0:22)", "category": "Security", "passed": _rule_ok("SSH")},
        {"rule": fmt_label, "category": "IaC Quality", "passed": fmt_passed},
    ]

    drift_status = "skipped"
    drift_items: list[dict[str, Any]] = []
    drift_message = "Live drift check skipped."

    lab_dir = INFRA_DIR / "environments" / "lab"
    if check_live_drift and not tf_bin:
        drift_status = "skipped"
        drift_message = "Terraform CLI not installed on this host."
    elif check_live_drift and (lab_dir / ".terraform").exists():
        try:
            detected = detect_terraform_drift(lab_dir, environment="lab", profile=profile)
            drift_items = [asdict(d) for d in detected]
            if drift_items:
                drift_status = "drift_detected"
                drift_message = f"Detected {len(drift_items)} out-of-band change(s) in lab."
            else:
                drift_status = "in_sync"
                drift_message = "Live AWS lab state matches Terraform configuration (0 drift)."
        except Exception as exc:  # noqa: BLE001
            drift_status = "error"
            drift_message = str(exc)
    elif check_live_drift:
        drift_status = "not_initialized"
        drift_message = "Run `terraform init -backend-config=backend.hcl` in infrastructure/environments/lab to enable live drift checks."

    all_passed = (not violations) and fmt_passed and drift_status in ("in_sync", "skipped", "not_initialized")

    return {
        "audited_at": datetime.now(timezone.utc).isoformat(),
        "policy_passed": (not violations) and fmt_passed,
        "overall_passed": all_passed,
        "checks": checks,
        "violations": violations,
        "drift_status": drift_status,
        "drift_message": drift_message,
        "drift_items": drift_items,
    }
