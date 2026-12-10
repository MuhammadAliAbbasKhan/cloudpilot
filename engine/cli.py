"""CloudPilot FinOps CLI entrypoint."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from engine.collectors import collect_demo_inventory, collect_live_inventory
from engine.recommenders import build_report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="cloudpilot",
        description="CloudPilot FinOps Engine: collect AWS telemetry, detect waste, recommend Terraform changes.",
    )
    parser.add_argument(
        "--mode",
        choices=["demo", "live"],
        default="demo",
        help="Execution mode: 'demo' uses deterministic local telemetry ($0 cost); 'live' queries AWS.",
    )
    parser.add_argument("--region", default="eu-north-1", help="Target AWS region")
    parser.add_argument("--profile", default="cloudpilot", help="AWS CLI named profile (live mode)")
    parser.add_argument("--role-arn", default=None, help="Read-only IAM Role ARN to assume (live mode)")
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
        )
    else:
        inventory = collect_demo_inventory(region=args.region)

    report = build_report(inventory)

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report.to_dict(), indent=2) + "\n", encoding="utf-8")

    print(
        f"CloudPilot FinOps Report ({report.mode} | {report.region})\n"
        f"  Monthly Spend:     ${report.total_monthly_spend_usd:.2f}\n"
        f"  Potential Savings: ${report.potential_monthly_savings_usd:.2f}/mo "
        f"(${report.potential_annual_savings_usd:.2f}/yr, {report.savings_percentage}%)\n"
        f"  Health Score:      {report.health_score}/100\n"
        f"  Recommendations:   {len(report.recommendations)} | Drift: {len(report.drift_items)}\n"
        f"  Saved to:          {output_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
