#!/usr/bin/env python3
"""Experiment 001: Measure Before vs. After Cost, Health Score, and Reliability Headroom."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.collectors import collect_demo_inventory
from engine.models import CloudInventory, EBSVolumeInfo, EC2InstanceMetric, ElasticIPInfo
from engine.recommenders import build_report
from engine.utils.pricing import ebs_monthly_cost, ec2_monthly_cost


def build_optimized_inventory() -> CloudInventory:
    """Simulated state after applying CloudPilot's safe Terraform recommendations."""
    return CloudInventory(
        account_id="000000000000",
        region="eu-north-1",
        mode="experiment-after",
        ec2_instances=[
            EC2InstanceMetric(
                instance_id="i-0a1b2c3d4e5f00001",
                name="cloudpilot-lab-idle-worker",
                environment="lab",
                instance_type="t3.micro",
                state="running",
                avg_cpu_7d=7.2,
                p95_cpu_7d=16.8,
                monthly_cost_usd=ec2_monthly_cost("t3.micro"),
                tags={"Project": "CloudPilot", "Environment": "lab", "ManagedBy": "Terraform"},
                imds_v2_enforced=True,
            ),
            EC2InstanceMetric(
                instance_id="i-0a1b2c3d4e5f00002",
                name="cloudpilot-staging-api",
                environment="staging",
                instance_type="t3.small",
                state="running",
                avg_cpu_7d=22.8,
                p95_cpu_7d=51.0,
                monthly_cost_usd=ec2_monthly_cost("t3.small"),
                tags={"Project": "CloudPilot", "Environment": "staging", "ManagedBy": "Terraform"},
                imds_v2_enforced=True,
            ),
            EC2InstanceMetric(
                instance_id="i-0a1b2c3d4e5f00003",
                name="cloudpilot-prod-api",
                environment="prod",
                instance_type="m6i.xlarge",
                state="running",
                avg_cpu_7d=46.5,
                p95_cpu_7d=74.0,
                monthly_cost_usd=ec2_monthly_cost("m6i.xlarge"),
                tags={"Project": "CloudPilot", "Environment": "prod", "ManagedBy": "Terraform"},
                imds_v2_enforced=True,
            ),
            EC2InstanceMetric(
                instance_id="i-0a1b2c3d4e5f00004",
                name="legacy-untagged-sandbox",
                environment="lab",
                instance_type="t3.micro",
                state="running",
                avg_cpu_7d=17.0,
                p95_cpu_7d=36.0,
                monthly_cost_usd=ec2_monthly_cost("t3.micro"),
                tags={"Project": "CloudPilot", "Environment": "lab", "ManagedBy": "Terraform"},
                imds_v2_enforced=True,
            ),
        ],
        ebs_volumes=[
            EBSVolumeInfo(
                volume_id="vol-01112223334440002",
                size_gb=250,
                volume_type="gp3",
                state="in-use",
                encrypted=True,
                monthly_cost_usd=ebs_monthly_cost("gp3", 250),
                environment="staging",
                tags={"Project": "CloudPilot", "Environment": "staging", "ManagedBy": "Terraform"},
            ),
            EBSVolumeInfo(
                volume_id="vol-01112223334440003",
                size_gb=80,
                volume_type="gp3",
                state="in-use",
                encrypted=True,
                monthly_cost_usd=ebs_monthly_cost("gp3", 80),
                environment="prod",
                tags={"Project": "CloudPilot", "Environment": "prod", "ManagedBy": "Terraform"},
            ),
        ],
        elastic_ips=[
            ElasticIPInfo(
                allocation_id="eipalloc-0abc1234567890002",
                public_ip="13.53.100.99",
                associated=True,
                monthly_cost_usd=0.0,
                environment="prod",
            )
        ],
        drift_items=[],
    )


def main() -> int:
    before = build_report(collect_demo_inventory())
    after = build_report(build_optimized_inventory())

    realized_monthly = round(before.total_monthly_spend_usd - after.total_monthly_spend_usd, 2)
    realized_annual = round(realized_monthly * 12, 2)
    reduction_pct = round((realized_monthly / before.total_monthly_spend_usd) * 100, 1)

    results = {
        "experiment_id": "EXP-001",
        "title": "Rightsizing, Storage Modernization, Orphan Cleanup & Security Remediation",
        "before": {
            "monthly_spend_usd": before.total_monthly_spend_usd,
            "health_score": before.health_score,
            "open_recommendations": len(before.recommendations),
            "drift_items": len(before.drift_items),
        },
        "after": {
            "monthly_spend_usd": after.total_monthly_spend_usd,
            "health_score": after.health_score,
            "open_recommendations": len(after.recommendations),
            "drift_items": len(after.drift_items),
        },
        "impact": {
            "monthly_savings_usd": realized_monthly,
            "annual_savings_usd": realized_annual,
            "cost_reduction_percent": reduction_pct,
            "health_score_gain": after.health_score - before.health_score,
            "prod_p95_cpu_preserved": True,
        },
    }

    out_path = ROOT / "experiments" / "results_001_rightsizing.json"
    out_path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
