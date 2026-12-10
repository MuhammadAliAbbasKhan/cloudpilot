import unittest

from engine.analyzers import analyze_inventory
from engine.models import CloudInventory, EBSVolumeInfo, ElasticIPInfo
from engine.utils.pricing import ebs_monthly_cost, ec2_monthly_cost, recommended_downsize


class TestPricingAndAnalyzers(unittest.TestCase):
    def test_pricing_helpers(self) -> None:
        self.assertGreater(ec2_monthly_cost("t3.large"), ec2_monthly_cost("t3.medium"))
        self.assertEqual(recommended_downsize("t3.large"), "t3.medium")
        self.assertIsNone(recommended_downsize("t3.nano"))
        self.assertGreater(ebs_monthly_cost("gp2", 100), ebs_monthly_cost("gp3", 100))

    def test_unattached_ebs_and_unused_eip_detected(self) -> None:
        inv = CloudInventory(
            account_id="579888123281",
            region="eu-north-1",
            mode="demo",
            ebs_volumes=[
                EBSVolumeInfo(
                    volume_id="vol-orphan",
                    size_gb=50,
                    volume_type="gp3",
                    state="available",
                    encrypted=True,
                    monthly_cost_usd=ebs_monthly_cost("gp3", 50),
                )
            ],
            elastic_ips=[
                ElasticIPInfo(
                    allocation_id="eipalloc-idle",
                    public_ip="13.53.1.2",
                    associated=False,
                )
            ],
        )
        categories = {f.category for f in analyze_inventory(inv)}
        self.assertIn("unattached_ebs", categories)
        self.assertIn("unused_eip", categories)


if __name__ == "__main__":
    unittest.main()
