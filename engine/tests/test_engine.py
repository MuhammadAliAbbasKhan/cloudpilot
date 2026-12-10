import unittest

from engine.analyzers import analyze_inventory, parse_terraform_plan_output
from engine.collectors import collect_demo_inventory
from engine.models import CloudInventory, EC2InstanceMetric
from engine.recommenders import build_report


class TestCloudPilotEngine(unittest.TestCase):
    def test_demo_inventory_produces_savings_and_patches(self) -> None:
        inventory = collect_demo_inventory()
        report = build_report(inventory)

        self.assertEqual(report.mode, "demo")
        self.assertGreater(report.total_monthly_spend_usd, 0)
        self.assertGreater(report.potential_monthly_savings_usd, 0)
        self.assertAlmostEqual(
            report.potential_annual_savings_usd,
            round(report.potential_monthly_savings_usd * 12, 2),
        )
        self.assertGreaterEqual(report.health_score, 0)
        self.assertLessEqual(report.health_score, 100)
        for rec in report.recommendations:
            self.assertTrue(rec.terraform_patch.strip())

    def test_prod_reliability_guardrail_blocks_aggressive_downsize(self) -> None:
        inv = CloudInventory(
            account_id="000000000000",
            region="eu-north-1",
            mode="demo",
            ec2_instances=[
                EC2InstanceMetric(
                    instance_id="i-prod-burst",
                    name="prod-burst-api",
                    environment="prod",
                    instance_type="m6i.xlarge",
                    state="running",
                    avg_cpu_7d=18.0,
                    p95_cpu_7d=38.0,
                    monthly_cost_usd=146.0,
                    tags={"Project": "CloudPilot", "Environment": "prod", "ManagedBy": "Terraform"},
                    imds_v2_enforced=True,
                )
            ],
        )
        findings = analyze_inventory(inv)
        rightsize_findings = [f for f in findings if f.category == "rightsizing"]
        self.assertEqual(rightsize_findings, [])

    def test_parse_terraform_plan_detects_drift(self) -> None:
        sample = """
          # module.security.aws_security_group.app will be updated in-place
          # module.compute.aws_instance.workload must be replaced
        """
        items = parse_terraform_plan_output("staging", sample)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0].action, "update")
        self.assertEqual(items[1].action, "replace")


if __name__ == "__main__":
    unittest.main()
