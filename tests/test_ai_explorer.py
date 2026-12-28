import io
import os
import unittest
from unittest.mock import patch

from app import app
from services.ai_agent.storage.explorer import FIELDS
from tests import test_ai_chat
from tests.test_ai_agent import BASE
from tests.test_ai_chat import ALICE, BOB


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh")
class Explorer(unittest.TestCase):
    setUp = test_ai_chat.ChatTests.setUp

    def query(self, user=ALICE, status=200, **query):
        response = self.client.post(BASE + "/data/explore", headers=user, json=query)
        self.assertEqual(response.status_code, status, response.text[:250])
        return response.json

    def test_explorer(self):
        sid = self.client.post(BASE + "/sessions", headers=ALICE, json={}).json["session_id"]
        result = self.client.post(
            BASE + "/chat",
            headers=ALICE,
            json={"session_id": sid, "message": "Explorer private test", "use_documents": False},
        ).json
        doc = self.client.post(
            BASE + "/documents",
            headers=ALICE,
            data={"file": (io.BytesIO(b"Explorer private test content"), "explorer.txt")},
        ).json
        did = doc["document_id"]
        self.addCleanup(self.client.delete, BASE + "/documents/" + did, headers=ALICE)
        self.addCleanup(self.client.delete, BASE + "/sessions/" + sid, headers=ALICE)
        report = self.client.post(
            BASE + "/tokens/report", headers=ALICE, json={"provider": "MiniLM"}
        ).json
        indexed = [r for r in report["rows"] if r["document_id"] == did]
        self.assertEqual(sum(r["input_tokens"] for r in indexed), doc["embedding_tokens"])
        catalog = self.query()
        self.assertTrue(catalog["chroma"])
        self.assertTrue(set(FIELDS) <= {i["name"] for i in catalog["items"]})
        for name in FIELDS:
            with self.subTest(name=name):
                data = self.query(mode="rows", name=name)
                self.assertTrue(data["structure"])
                self.assertNotIn("blob", data["fields"])
        versions = self.query(mode="rows", name="ai_agent_versions")
        self.assertNotIn("configuration", versions["fields"])
        self.assertIn("general", {v["agent_id"] for v in versions["rows"]})
        self.assertTrue(self.query(mode="rows", name="ai_migrations")["restricted"])
        self.query(mode="rows", name="pg_authid", status=403)
        self.query(mode="rows", name="ai_messages", sort="request_key", status=400)
        messages = {
            "mode": "rows",
            "name": "ai_messages",
            "search": sid,
            "column": "session_id",
            "exact": True,
            "sort": "sequence",
        }
        self.assertEqual(self.query(BOB, **messages)["total"], 0)
        self.assertEqual(self.query(**messages)["rows"][0]["content"], "Explorer private test")
        flow = {"mode": "flow", "id": result["workflow_id"]}
        self.assertTrue(self.query(**flow)["checkpoints"])
        self.query(BOB, 403, **flow)
        self.assertTrue(self.query(mode="integrity", id=did)["verified"])
        self.query(BOB, 403, mode="integrity", id=did)
        collection = {"database": "chroma", "name": "bmf_knowledge"}
        rows = dict(**collection, mode="rows", column="document_id", search=did)
        self.assertEqual(self.query(BOB, **rows)["rows"], [])
        vec = self.query(**rows)["rows"][0]
        self.assertEqual(vec["dimensions"], 384)
        similar = dict(**collection, mode="similar", vector=vec["vector_id"])
        self.assertEqual(self.query(**similar)["matches"][0]["document_id"], did)
        self.query(BOB, 403, **similar)
        self.query(BOB, 403, mode="audit", **collection)
        with patch.dict(app.config, AI_EXPLORER_ADMINS="bob"):
            self.assertEqual(self.query(BOB, **messages)["total"], 2)
            self.assertTrue(self.query(BOB, mode="audit", **collection)["checked"])
            self.assertTrue(self.query(BOB, mode="rows", name="ai_migrations")["rows"])
