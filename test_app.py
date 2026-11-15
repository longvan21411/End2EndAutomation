import json
import unittest
from app import app, items

class APITestCase(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        # Reset items for each test
        items.clear()
        items.extend([
            {"id": 1, "name": "Item 1", "description": "This is item 1"},
            {"id": 2, "name": "Item 2", "description": "This is item 2"}
        ])

    def test_home(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertIn("message", data)

    def test_get_items(self):
        response = self.client.get("/api/items")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(len(data), 2)
        self.assertEqual(data[0]["name"], "Item 1")

    def test_get_item_by_id_success(self):
        response = self.client.get("/api/items/1")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["id"], 1)
        self.assertEqual(data["name"], "Item 1")

    def test_get_item_by_id_not_found(self):
        response = self.client.get("/api/items/999")
        self.assertEqual(response.status_code, 404)
        data = response.get_json()
        self.assertIn("error", data)

    def test_create_item_success(self):
        new_item_payload = {"name": "New Item", "description": "New Description"}
        response = self.client.post(
            "/api/items",
            data=json.dumps(new_item_payload),
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 201)
        data = response.get_json()
        self.assertEqual(data["id"], 3)
        self.assertEqual(data["name"], "New Item")
        self.assertEqual(data["description"], "New Description")

        # Verify it was added
        get_res = self.client.get("/api/items")
        self.assertEqual(len(get_res.get_json()), 3)

    def test_create_item_invalid_payload(self):
        response = self.client.post(
            "/api/items",
            data=json.dumps({"description": "Missing name"}),
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        data = response.get_json()
        self.assertIn("error", data)

if __name__ == "__main__":
    unittest.main()
