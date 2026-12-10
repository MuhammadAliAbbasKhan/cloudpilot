import unittest

from engine.collectors import collect_demo_inventory
from engine.recommenders import build_report


class TestFinOpsPipelineIntegration(unittest.TestCase):
    def test_recommendations_sorted_by_savings_descending(self) -> None:
        report = build_report(collect_demo_inventory())
        savings = [r.monthly_savings_usd for r in report.recommendations]
        self.assertEqual(savings, sorted(savings, reverse=True))
        self.assertEqual(report.inventory_summary["recommendations"], len(report.recommendations))


if __name__ == "__main__":
    unittest.main()
