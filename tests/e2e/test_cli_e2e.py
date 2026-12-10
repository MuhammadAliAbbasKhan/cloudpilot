import json
import tempfile
import unittest
from pathlib import Path

from engine.cli import main


class TestCLIEndToEnd(unittest.TestCase):
    def test_cli_generates_valid_json_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_file = Path(tmpdir) / "report.json"
            exit_code = main(["--mode", "demo", "--output", str(out_file)])
            self.assertEqual(exit_code, 0)
            self.assertTrue(out_file.exists())

            data = json.loads(out_file.read_text(encoding="utf-8"))
            self.assertEqual(data["mode"], "demo")
            self.assertIn("recommendations", data)
            self.assertGreater(data["potential_annual_savings_usd"], 0)


if __name__ == "__main__":
    unittest.main()
