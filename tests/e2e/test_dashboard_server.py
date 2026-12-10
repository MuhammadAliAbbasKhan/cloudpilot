import json
import re
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from dashboard.serve import CloudPilotHandler, ReusableThreadingTCPServer

ROOT = Path(__file__).resolve().parents[2]
DASHBOARD_DIR = ROOT / "dashboard"


class TestDashboardServerAndUIContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ReusableThreadingTCPServer(("127.0.0.1", 0), CloudPilotHandler)
        cls.port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def _request(self, method: str, path: str, body: dict | None = None) -> tuple[int, str]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:  # noqa: S310
                return resp.status, resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            try:
                return exc.code, exc.read().decode("utf-8")
            finally:
                exc.close()

    def test_all_js_dom_ids_exist_in_html_or_templates(self) -> None:
        html = (DASHBOARD_DIR / "index.html").read_text(encoding="utf-8")
        js = (DASHBOARD_DIR / "app.js").read_text(encoding="utf-8")
        html_ids = set(re.findall(r'id="([^"]+)"', html))
        dyn_ids = set(re.findall(r'id="([^"]+)"', js))
        used_ids = set(re.findall(r'getElementById\("([^"]+)"\)', js))
        self.assertEqual(sorted(used_ids - html_ids - dyn_ids), [])

    def test_static_assets_serve_cleanly(self) -> None:
        for asset in ("/", "/styles.css", "/app.js"):
            status, body = self._request("GET", asset)
            self.assertEqual(status, 200, f"Expected 200 for {asset}")
            self.assertGreater(len(body), 100)

    def test_api_profiles_and_history_endpoints(self) -> None:
        status, body = self._request("GET", "/api/profiles")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertIn("profiles", data)
        self.assertIn("regions", data)
        self.assertIn("active", data)

        h_status, h_body = self._request("GET", "/api/history")
        self.assertEqual(h_status, 200)
        h_data = json.loads(h_body)
        self.assertIn("snapshots", h_data)

    def test_api_audit_offline_policy_passes(self) -> None:
        status, body = self._request("POST", "/api/audit", {"check_live_drift": False})
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertTrue(data["policy_passed"])
        self.assertEqual(data["violations"], [])
        self.assertEqual(len(data["checks"]), 5)

    def test_api_connect_rejects_empty_session_keys(self) -> None:
        status, body = self._request(
            "POST",
            "/api/connect",
            {"auth_method": "keys", "access_key_id": "", "secret_access_key": ""},
        )
        self.assertEqual(status, 400)
        self.assertIn("error", json.loads(body))


if __name__ == "__main__":
    unittest.main()
