import json
import logging
import unittest

from app import app
from observability.logging import JSONFormatter


class ObservabilityTestCase(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_correlation_id_generated(self):
        """Ensure X-Request-ID is automatically generated and returned when not provided."""
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("X-Request-ID", response.headers)
        request_id = response.headers["X-Request-ID"]
        self.assertTrue(request_id.startswith("req-"))

    def test_correlation_id_preserved(self):
        """Ensure incoming X-Request-ID is preserved and propagated in response headers."""
        custom_id = "trace-custom-correlation-12345"
        response = self.client.get("/", headers={"X-Request-ID": custom_id})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("X-Request-ID"), custom_id)

    def test_structured_json_formatter(self):
        """Ensure JSONFormatter outputs standard JSON with correlation fields."""
        formatter = JSONFormatter()
        record = logging.LogRecord(
            name="test_logger",
            level=logging.INFO,
            pathname="test.py",
            lineno=10,
            msg="Operational health check passed",
            args=(),
            exc_info=None,
        )

        formatted_json = formatter.format(record)
        data = json.loads(formatted_json)

        self.assertIn("timestamp", data)
        self.assertEqual(data["level"], "INFO")
        self.assertEqual(data["logger"], "test_logger")
        self.assertEqual(data["message"], "Operational health check passed")
        self.assertIn("request_id", data)

    def test_prometheus_metrics_endpoint(self):
        """Ensure /metrics endpoint exposes valid Prometheus metrics."""
        # Trigger an endpoint to record request metric
        self.client.get("/")

        response = self.client.get("/metrics")
        self.assertEqual(response.status_code, 200)
        content = response.data.decode("utf-8")

        self.assertIn("http_requests_total", content)
        self.assertIn("http_request_duration_seconds", content)
        self.assertIn("app_info", content)

    def test_business_metrics_incrementation(self):
        """Ensure business metrics for Newt AI and FinQ are tracked in /metrics."""
        # Execute Newt AI inference
        self.client.post("/api/newt-ai/infer", json={"prompt": "Telemetry test prompt"})

        # Execute FinQ analysis
        self.client.post("/api/finq/analyze", json={"asset": "EQUITY", "amount": 5000})

        response = self.client.get("/metrics")
        self.assertEqual(response.status_code, 200)
        content = response.data.decode("utf-8")

        self.assertIn("newt_ai_inferences_total", content)
        self.assertIn("finq_analyses_total", content)

    def test_health_and_liveness_probes(self):
        """Ensure /health, /healthz, /livez, and /readyz operational probes respond correctly."""
        # Test /health and /healthz
        for path in ["/health", "/healthz"]:
            res = self.client.get(path)
            self.assertEqual(res.status_code, 200)
            data = res.get_json()
            self.assertEqual(data["status"], "healthy")
            self.assertIn("uptime_seconds", data)
            self.assertIn("services", data)
            self.assertEqual(data["services"]["newt_ai"], "healthy")
            self.assertEqual(data["services"]["finq"], "healthy")
            self.assertIn("diagnostics", data)

        # Test /livez
        res_live = self.client.get("/livez")
        self.assertEqual(res_live.status_code, 200)
        self.assertEqual(res_live.get_json()["status"], "alive")

        # Test /readyz
        res_ready = self.client.get("/readyz")
        self.assertEqual(res_ready.status_code, 200)
        self.assertEqual(res_ready.get_json()["status"], "ready")


if __name__ == "__main__":
    unittest.main()
