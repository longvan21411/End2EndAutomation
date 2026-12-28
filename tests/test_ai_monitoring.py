import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import httpx2 as httpx
import psycopg

from app import app
from services.ai_agent import monitoring
from tests.test_ai_agent import AUTH, BASE, OPTIONS
from tests.test_ai_chat import ALICE, USERS


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.path = BASE + "/monitor"
        self.factory = Mock()
        self.enterContext(
            patch.dict(
                app.config,
                AI_AGENT_USER_TOKENS=USERS,
                AI_AGENT_TOKEN="test-access",
                BMF_OPTIONS=OPTIONS,
                BMF_CLIENT_FACTORY=self.factory,
                AI_DATABASE={"password": "not-a-real-password"},
                AI_RAG={
                    **app.config["AI_RAG"],
                    "host": "localhost",
                    "port": 8000,
                    "directory": self.root / "docs",
                },
            )
        )
        self.connect = self.enterContext(patch("services.ai_agent.routes.connect"))
        self.connect.return_value.execute.return_value.fetchone.return_value = {"ok": 1}
        self.enterContext(patch("services.ai_agent.storage.traces.record"))
        self.get = self.enterContext(patch.object(monitoring.httpx, "get"))
        self.get.return_value.json.return_value = {"nanosecond heartbeat": 123}
        self.model = self.root / "archive"
        self.enterContext(
            patch.object(monitoring.embeddings, "archive_path", return_value=self.model)
        )

    def test_individual_access(self):
        self.assertEqual(self.client.get(self.path).status_code, 401)
        self.assertEqual(self.client.get(self.path, headers=AUTH).status_code, 403)
        self.assertEqual(self.client.get(self.path + "?host=other", headers=ALICE).status_code, 400)
        self.get.assert_not_called()

    def test_live_checks_without_inference_or_download(self):
        response = self.client.get(self.path, headers=ALICE)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        checks = response.json["checks"]
        self.assertEqual(checks["bmf"]["state"], "untested")
        self.assertEqual(checks["minilm"]["state"], "missing")
        for name in ("postgresql", "chroma", "documents"):
            self.assertEqual(checks[name]["state"], "healthy")
            self.assertGreaterEqual(checks[name]["ms"], 0)
        self.assertEqual(list((self.root / "docs").iterdir()), [])
        self.get.assert_called_once_with(
            "http://localhost:8000/api/v2/heartbeat", timeout=3, trust_env=False
        )
        self.factory.assert_not_called()
        self.assertNotIn(OPTIONS["api_key"], response.text)
        self.assertNotIn(str(self.root), response.text)

    def test_outages_are_independent_and_redacted(self):
        self.connect.side_effect = psycopg.OperationalError("private detail")
        self.get.side_effect = httpx.ReadTimeout("private timeout")
        self.model.write_bytes(b"broken")
        app.config["BMF_OPTIONS"] = {}
        response = self.client.get(self.path, headers=ALICE)
        self.assertNotIn("private", response.text)
        checks = response.json["checks"]
        self.assertEqual(checks["postgresql"]["state"], "failed")
        self.assertEqual(checks["chroma"]["state"], "timeout")
        self.assertEqual(checks["documents"]["state"], "healthy")
        self.assertEqual(checks["minilm"]["state"], "invalid")
        self.assertEqual(checks["bmf"]["state"], "unconfigured")
        self.connect.assert_called_once()

    def test_invalid_heartbeat_and_unwritable_storage(self):
        self.get.return_value.json.return_value = {"status": "ok"}
        (self.root / "docs").touch()
        checks = self.client.get(self.path, headers=ALICE).json["checks"]
        self.assertEqual(checks["documents"]["state"], "failed")
        self.assertEqual(checks["chroma"]["state"], "failed")
        self.assertEqual(checks["postgresql"]["state"], "healthy")
