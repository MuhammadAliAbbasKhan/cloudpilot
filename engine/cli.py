"""CloudPilot FinOps CLI entrypoint."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from engine.collectors import collect_demo_inventory, collect_live_inventory
from engine.recommenders import build_report
from engine.utils.history import record_snapshot


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="cloudpilot",
        description="CloudPilot FinOps Engine: collect real AWS telemetry, detect waste, recommend Terraform changes.",
    )
    parser.add_argument(
        "--mode",
        choices=["live", "demo"],
        default="live",
        help="Execution mode: 'live' queries your real AWS account (default); 'demo' is for offline unit tests.",
    )
    parser.add_argument(
        "--region",
        default=os.environ.get("AWS_DEFAULT_REGION", "eu-north-1"),
        help="Target AWS region",
    )
    parser.add_argument(
        "--profile",
        default=os.environ.get("AWS_PROFILE", "cloudpilot"),
        help="AWS CLI named profile (live mode)",
    )
    parser.add_argument(
        "--role-arn",
        default=os.environ.get("CLOUDPILOT_FINOPS_ROLE_ARN"),
        help="Read-only IAM Role ARN to assume via STS (live mode)",
    )
    parser.add_argument(
        "--all-regions",
        action="store_true",
        help="Scan all enabled AWS regions in parallel to catch zombie resources (live mode)",
    )
    parser.add_argument(
        "--output",
        default="dashboard/data/report.json",
        help="Path to write JSON FinOps report",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    if args.mode == "live":
        inventory = collect_live_inventory(
            region=args.region,
            profile=args.profile,
            role_arn=args.role_arn,
            scan_all_regions=args.all_regions,
        )
    else:
        inventory = collect_demo_inventory(region=args.region)

    report = build_report(inventory)
    report_dict = report.to_dict()

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report_dict, indent=2) + "\n", encoding="utf-8")
    if args.mode == "live":
        record_snapshot(report_dict)

    print(
        f"CloudPilot FinOps Report ({report.mode.upper()} | Account {report.account_id} | {report.region} | {len(report.scanned_regions)} region(s))\n"
        f"  Identity:          {report.identity_arn}\n"
        f"  Monthly Spend:     ${report.total_monthly_spend_usd:.2f}\n"
        f"  Potential Savings: ${report.potential_monthly_savings_usd:.2f}/mo "
        f"(${report.potential_annual_savings_usd:.2f}/yr, {report.savings_percentage}%)\n"
        f"  Health Score:      {report.health_score}/100\n"
        f"  Resources:         S3={report.inventory_summary['s3_buckets']} "
        f"DDB={report.inventory_summary['dynamodb_tables']} "
        f"Budgets={report.inventory_summary['budgets']} "
        f"VPC={report.inventory_summary['vpcs']} "
        f"SG={report.inventory_summary['security_groups']} "
        f"EC2={report.inventory_summary['ec2_instances']}\n"
        f"  Recommendations:   {len(report.recommendations)} | Drift: {len(report.drift_items)}\n"
        f"  Saved to:          {output_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
