import unittest
from unittest.mock import Mock, patch

from langchain_core.messages import AIMessage

from app import app
from services.ai_agent.limits import RateLimit
from services.ai_agent.rag import retrieve
from services.ai_agent.tools.registry import execute
from tests.test_ai_agent import AUTH, BASE, OPTIONS


class OperationsTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.enterContext(
            patch.dict(
                app.config,
                AI_AGENT_USER_TOKENS='{"reader":"reader-key"}',
                AI_AGENT_TOKEN="test-access",
                BMF_OPTIONS=OPTIONS,
                BMF_CLIENT_FACTORY=Mock(),
            )
        )
        self.enterContext(patch.dict(app.extensions, ai_limit=RateLimit(1)))

    def test_rate_window_and_identity(self):
        with patch("services.ai_agent.limits.monotonic", return_value=1) as now:

            def post(headers):
                return self.client.post(BASE + "/infer", headers=headers, json={})

            self.assertEqual(post({}).status_code, 401)
            self.assertEqual(post(AUTH).status_code, 400)
            response = post(AUTH)
            self.assertEqual(response.status_code, 429)
            self.assertEqual(response.headers["Retry-After"], "60")
            self.assertEqual(post({"Authorization": "Bearer reader-key"}).status_code, 400)
            now.return_value = 61
            self.assertEqual(post(AUTH).status_code, 400)

    def test_request_cap_and_redaction(self):
        private = "sensitive-example"
        with self.assertLogs("observability.access", level="INFO") as logs:
            response = self.client.post(
                BASE + "/infer",
                headers={**AUTH, "X-Request-ID": private},
                json={"prompt": "x" * 140000},
            )
            self.client.get(BASE + "/" + private)
        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.json["error"]["code"], "too_large")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertNotIn(private, str(logs.output))
        self.assertNotIn(private, self.client.get("/metrics").text)

    def test_activity(self):
        app.config["BMF_CLIENT_FACTORY"].return_value.invoke.return_value = AIMessage(
            content="ok", usage_metadata={"input_tokens": 5, "output_tokens": 2, "total_tokens": 7}
        )
        reply = self.client.post(BASE + "/infer", headers=AUTH, json={"prompt": "hidden-query"})
        self.assertEqual(reply.status_code, 200)
        execute("hidden-tool", {}, set())
        db = Mock()
        db.execute.return_value.fetchall.return_value = []
        retrieve.search(db, None, None, False, "hidden-query", 4)
        body = self.client.get("/metrics").text
        for fragment in [
            'ai_dependency_checks_total{component="bmf",outcome="ok"}',
            'ai_tokens_total{direction="input"}',
            'ai_tool_calls_total{outcome="denied",tool="unknown"}',
            'ai_retrieval_total{kind="documents",outcome="empty"}',
            'http_request_duration_seconds_count{endpoint="ai_agent.inference"',
        ]:
            self.assertIn(fragment, body)
        for private in ("hidden-tool", "hidden-query", "reader-key", "fake-upstream-key"):
            self.assertNotIn(private, body)
