import tempfile
import unittest
from pathlib import Path

from engine.analyzers.governance import build_dry_run_remediation_plan, build_tag_compliance_matrix
from engine.analyzers.policy_runner import run_policy_and_drift_audit
from engine.collectors import collect_demo_inventory
from engine.recommenders import build_report
from engine.utils.greenops import compute_greenops_summary
from engine.utils.history import get_history, record_snapshot
from engine.utils.notifier import build_alert_payload, detect_webhook_provider


class TestAdvancedFinOpsFeatures(unittest.TestCase):
    def test_sqlite_history_records_and_reads_chronologically(self) -> None:
        report = build_report(collect_demo_inventory()).to_dict()
        with tempfile.TemporaryDirectory() as tmpdir:
            db = Path(tmpdir) / "history.db"
            record_snapshot(report, db_path=db)
            report["health_score"] = 92
            record_snapshot(report, db_path=db)

            snaps = get_history(account_id="000000000000", db_path=db)
            self.assertEqual(len(snaps), 2)
            self.assertEqual(snaps[0]["health_score"], 17)
            self.assertEqual(snaps[1]["health_score"], 92)

    def test_webhook_provider_detection_and_payloads(self) -> None:
        self.assertEqual(detect_webhook_provider("https://hooks.slack.com/services/T0/B0/X"), "slack")
        self.assertEqual(detect_webhook_provider("https://discord.com/api/webhooks/123/abc"), "discord")
        report = build_report(collect_demo_inventory()).to_dict()

        slack_payload = build_alert_payload(report, provider="slack")
        self.assertIn("blocks", slack_payload)

        discord_payload = build_alert_payload(report, provider="discord")
        self.assertIn("embeds", discord_payload)
        self.assertEqual(discord_payload["username"], "CloudPilot FinOps")

    def test_tag_compliance_and_dry_run_remediation_plan(self) -> None:
        inv = collect_demo_inventory()
        report = build_report(inv)
        matrix = build_tag_compliance_matrix(inv)
        self.assertEqual(matrix["total_taggable_resources"], 7)
        self.assertLess(matrix["overall_compliance_pct"], 100)
        self.assertTrue(len(matrix["non_compliant_resources"]) >= 1)

        plan = build_dry_run_remediation_plan(inv, report.recommendations)
        self.assertTrue(any("--dry-run" in item["command"] for item in plan))
        self.assertTrue(any(item["requires_snapshot"] for item in plan))

    def test_greenops_stockholm_vs_high_carbon_region(self) -> None:
        stockholm = compute_greenops_summary("eu-north-1", ["t3.medium"], 100)
        mumbai = compute_greenops_summary("ap-south-1", ["t3.medium"], 100)
        self.assertLess(stockholm["estimated_co2_kg_month"], mumbai["estimated_co2_kg_month"])
        self.assertEqual(stockholm["tier"], "Ultra-Green")

    def test_policy_audit_passes_offline(self) -> None:
        result = run_policy_and_drift_audit(check_live_drift=False)
        self.assertTrue(result["policy_passed"])
        self.assertEqual(result["violations"], [])
        self.assertEqual(len(result["checks"]), 5)


if __name__ == "__main__":
    unittest.main()
