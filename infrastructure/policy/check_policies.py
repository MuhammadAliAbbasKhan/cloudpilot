#!/usr/bin/env python3
"""Static Policy-as-Code guardrail scanner for CloudPilot Terraform files.

Enforces FinOps and security baselines without requiring external binaries:
1. No hardcoded AWS access keys (AKIA...) anywhere in infrastructure/
2. Every aws_instance enforces IMDSv2 (http_tokens = "required")
3. Every root_block_device enables encryption (encrypted = true) and avoids gp2
4. No security group exposes SSH (port 22) to 0.0.0.0/0
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

AWS_KEY_RE = re.compile(r"AKIA[0-9A-Z]{16}")


def scan_infrastructure(root: Path) -> list[str]:
    violations: list[str] = []

    for tf_file in sorted(root.rglob("*.tf")):
        if ".terraform" in tf_file.parts:
            continue
        text = tf_file.read_text(encoding="utf-8")
        rel = tf_file.relative_to(root.parent)

        if AWS_KEY_RE.search(text):
            violations.append(f"[SECRET] {rel}: hardcoded AWS Access Key detected")

        if 'resource "aws_instance"' in text:
            if 'http_tokens' not in text or '"required"' not in text:
                violations.append(f"[SECURITY] {rel}: aws_instance missing IMDSv2 http_tokens = \"required\"")
            if "encrypted" not in text or "encrypted             = true" not in text and "encrypted = true" not in text:
                violations.append(f"[SECURITY] {rel}: aws_instance root_block_device must set encrypted = true")
            if 'volume_type' in text and '"gp2"' in text:
                violations.append(f"[FINOPS] {rel}: legacy gp2 volume detected; use gp3")

        if 'resource "aws_security_group"' in text:
            # Check for ingress blocks with port 22 and 0.0.0.0/0
            for block in re.findall(r"ingress\s*\{[^}]*\}", text, flags=re.DOTALL):
                if re.search(r"from_port\s*=\s*22\b", block) and "0.0.0.0/0" in block:
                    violations.append(f"[SECURITY] {rel}: SSH port 22 exposed to 0.0.0.0/0")

    return violations


def main() -> int:
    infra_root = Path(__file__).resolve().parents[1]
    violations = scan_infrastructure(infra_root)
    if violations:
        print("Policy-as-Code check FAILED:")
        for v in violations:
            print(f"  - {v}")
        return 1
    print("Policy-as-Code check PASSED: all CloudPilot Terraform guardrails satisfied.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
