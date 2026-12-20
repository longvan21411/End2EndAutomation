import unittest

from app import app, items


class APITestCase(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        items.clear()
        items.extend(
            [
                {"id": 1, "name": "Item 1", "description": "This is item 1"},
                {"id": 2, "name": "Item 2", "description": "This is item 2"},
            ]
        )

    def test_home(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertIn("services", data)
        self.assertIn("newt_ai", data["services"])
        self.assertIn("finq", data["services"])

    def test_get_items(self):
        response = self.client.get("/api/items")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(len(data), 2)

    def test_create_item_success(self):
        payload = {"name": "Test Item", "description": "Desc"}
        response = self.client.post("/api/items", json=payload)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["name"], "Test Item")

    # Newt AI Tests
    def test_newt_ai_status(self):
        response = self.client.get("/api/newt-ai/status")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["status"], "online")

    def test_newt_ai_config_get_and_post(self):
        # GET config
        get_res = self.client.get("/api/newt-ai/config")
        self.assertEqual(get_res.status_code, 200)
        orig_config = get_res.get_json()

        # POST config update
        update_payload = {"temperature": 0.3}
        post_res = self.client.post("/api/newt-ai/config", json=update_payload)
        self.assertEqual(post_res.status_code, 200)
        updated_data = post_res.get_json()["config"]
        self.assertEqual(updated_data["temperature"], 0.3)

        # Revert back
        default_temp = orig_config.get("temperature", 0.7)
        self.client.post("/api/newt-ai/config", json={"temperature": default_temp})

    def test_newt_ai_infer(self):
        payload = {"prompt": "Analyze market sentiment"}
        response = self.client.post("/api/newt-ai/infer", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertIn("response", data)
        self.assertEqual(data["service"], "Newt AI")

    # FinQ Tests
    def test_finq_status(self):
        response = self.client.get("/api/finq/status")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["status"], "online")

    def test_finq_config_get_and_post(self):
        # GET config
        get_res = self.client.get("/api/finq/config")
        self.assertEqual(get_res.status_code, 200)
        orig_config = get_res.get_json()

        # POST config update
        update_payload = {"risk_tolerance_threshold": 0.20}
        post_res = self.client.post("/api/finq/config", json=update_payload)
        self.assertEqual(post_res.status_code, 200)
        self.assertEqual(post_res.get_json()["config"]["risk_tolerance_threshold"], 0.20)

        # Revert back
        default_risk = orig_config.get("risk_tolerance_threshold", 0.15)
        self.client.post("/api/finq/config", json={"risk_tolerance_threshold": default_risk})

    def test_finq_analyze(self):
        payload = {"asset": "EQUITY", "amount": 5000}
        response = self.client.post("/api/finq/analyze", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["asset"], "EQUITY")
        self.assertIn("recommendation", data)

    def test_finq_analyze_invalid_asset(self):
        payload = {"asset": "UNSUPPORTED_ASSET", "amount": 100}
        response = self.client.post("/api/finq/analyze", json=payload)
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.get_json())


if __name__ == "__main__":
    unittest.main()
