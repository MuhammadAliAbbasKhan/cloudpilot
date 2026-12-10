"""Terraform infrastructure drift detector."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from engine.models import DriftItem

_PLAN_LINE_RE = re.compile(
    r"^\s*#\s+(?P<addr>[^\s]+)\s+(?:will be|must be)\s+(?P<action>created|updated in-place|destroyed|replaced)",
    re.MULTILINE,
)


def parse_terraform_plan_output(environment: str, plan_output: str) -> list[DriftItem]:
    """Parse `terraform plan -no-color` stdout into structured DriftItem objects."""
    items: list[DriftItem] = []
    for match in _PLAN_LINE_RE.finditer(plan_output):
        raw_action = match.group("action")
        action = (
            "update"
            if "updated" in raw_action
            else "replace"
            if "replaced" in raw_action
            else "destroy"
            if "destroyed" in raw_action
            else "create"
        )
        addr = match.group("addr")
        items.append(
            DriftItem(
                environment=environment,
                resource_address=addr,
                action=action,
                summary=f"Terraform plan detected {raw_action} on {addr}",
            )
        )
    return items


def detect_terraform_drift(
    tf_dir: str | Path,
    environment: str,
    profile: str | None = None,
) -> list[DriftItem]:
    """Run read-only `terraform plan -detailed-exitcode` and return any drift items.

    Exit code 0 = no drift; 2 = drift detected; 1 = error.
    """
    env = os.environ.copy()
    if profile:
        env["AWS_PROFILE"] = profile

    proc = subprocess.run(
        ["terraform", f"-chdir={tf_dir}", "plan", "-detailed-exitcode", "-no-color", "-input=false"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0:
        return []
    if proc.returncode == 2:
        return parse_terraform_plan_output(environment, proc.stdout)
    raise RuntimeError(f"Terraform drift check failed in {tf_dir}: {proc.stderr.strip()}")
