import io
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from langchain_core.messages import AIMessage

from app import app
from services.ai_agent.rag import ingest, retrieve
from services.ai_agent.rag.embeddings import Chroma
from services.ai_agent.reconcile_documents import reconcile
from tests import test_ai_chat
from tests.test_ai_agent import BASE
from tests.test_ai_chat import ALICE, BOB

DOCS = BASE + "/documents"
SAMPLE = Path("bmf-ai-agents/data/platform-guide.pdf")
QUESTION = "Where can I collect Prometheus counters?"


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh")
class Integration(unittest.TestCase):
    setUp = test_ai_chat.ChatTests.setUp

    def upload(self, data, name, code=201):
        response = self.client.post(DOCS, headers=ALICE, data={"file": (io.BytesIO(data), name)})
        self.assertEqual(response.status_code, code, response.text)
        return response.json

    def search(self, q=QUESTION, user=ALICE):
        r = self.client.post(BASE + "/search", headers=user, json={"query": q, "top_k": 1})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json["matches"]

    def test_upload(self):
        self.upload(b"bad", "bad.pdf", 400)
        self.upload(b"text", "../escape.txt", 400)
        self.upload(b"bad", "x.exe", 415)
        doc = self.upload(SAMPLE.read_bytes(), SAMPLE.name)
        self.upload(SAMPLE.read_bytes(), "copy.md", 400)
        self.assertEqual(self.upload(SAMPLE.read_bytes(), "copy.pdf", 200), doc)
        self.assertGreater(doc["chunk_count"], 2)
        self.assertIn("GET /metrics", self.search()[0]["excerpt"])

    def test_restart(self):
        matches = self.search()
        self.assertIn("GET /metrics", matches[0]["excerpt"])
        citation = matches[0]["citation"]
        self.assertEqual(citation["page"], 1)
        path = DOCS + "/" + citation["document_id"]
        self.assertEqual(self.client.get(path, headers=ALICE).json["revision"], 1)
        self.assertEqual(self.search(user=BOB), [])
        self.assertEqual(self.client.get(DOCS, headers=BOB).json["items"], [])
        self.assertEqual(self.client.get(path, headers=BOB).status_code, 404)
        self.assertEqual(self.client.post(path + "/reindex", headers=BOB).status_code, 404)
        self.assertEqual(self.client.delete(path, headers=BOB).status_code, 404)
        sid = self.client.post(BASE + "/sessions", headers=ALICE, json={}).json["session_id"]
        invoke = self.factory.return_value.invoke
        invoke.return_value = AIMessage(content="Use GET /metrics [1].")
        body = {"session_id": sid, "message": QUESTION, "top_k": 1}
        auth = {**ALICE, "Idempotency-Key": "sample"}
        r = self.client.post(BASE + "/chat", headers=auth, json=body)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json["citations"], [{"reference": 1, **citation}])
        self.assertEqual(r.json["retrieval"]["searches"][0]["references"], [citation])
        evidence = json.loads(invoke.call_args.args[0][-1].content)["evidence"]
        self.assertIn("GET /metrics", evidence[0]["text"])
        self.assertEqual(self.client.post(BASE + "/chat", headers=auth, json=body).json, r.json)
        invoke.assert_called_once()
        missing = self.client.post(
            BASE + "/chat",
            headers=ALICE,
            json={
                "session_id": sid,
                "message": "Where do penguins live in Antarctica?",
                "use_documents": True,
            },
        )
        self.assertEqual(missing.json["answer"], retrieve.MISSING)
        self.assertEqual(missing.json["citations"], [])
        invoke.assert_called_once()
        self.assertEqual(self.client.post(path + "/reindex", headers=ALICE).json["revision"], 2)
        with patch.object(Chroma, "write", side_effect=ingest.Unavailable):
            self.assertEqual(self.client.post(path + "/reindex", headers=ALICE).status_code, 503)
        self.assertEqual(self.search()[0]["citation"]["revision"], 2)
        self.assertEqual(self.client.delete(path, headers=ALICE).status_code, 204)
        self.assertEqual(self.search(), [])
        history = self.client.get(BASE + "/sessions/" + sid, headers=ALICE).json
        self.assertEqual(history["items"][1]["citations"], [])
        self.assertEqual(history["items"][1]["retrieval"]["searches"][0]["references"], [])
        old = self.upload(b"apricot harvest calendar", "orchard.md")
        new = self.upload(b"zebra habitat in Africa", "orchard.md", 200)
        self.assertEqual(old["document_id"], new["document_id"])
        self.assertEqual(new["revision"], 2)
        self.assertEqual(self.search("apricot harvest calendar"), [])
        self.assertEqual(self.search("zebra habitat in Africa")[0]["citation"]["line_start"], 1)
        path = DOCS + "/" + new["document_id"]
        with patch.object(Chroma, "remove", side_effect=ingest.Unavailable):
            self.assertEqual(self.client.delete(path, headers=ALICE).status_code, 202)
        self.assertEqual(self.search("zebra habitat in Africa"), [])
        self.assertEqual(self.client.delete(path, headers=ALICE).status_code, 204)
        with patch.object(Chroma, "write", side_effect=ingest.Unavailable):
            self.upload(b"recovery example", "recovery.txt", 503)
        self.assertEqual(
            reconcile(
                app.config["AI_DATABASE"], ingest.Options.model_validate(app.config["AI_RAG"])
            ),
            0,
        )
        recovered = self.search("recovery example")[0]["citation"]
        self.assertEqual(recovered["revision"], 2)
        self.assertEqual(
            self.client.delete(DOCS + "/" + recovered["document_id"], headers=ALICE).status_code,
            204,
        )
        self.assertFalse(list(Path(os.environ["AI_ORIGINALS_DIR"]).iterdir()))

    def test_repository(self):
        rows = self.client.get(DOCS, headers=ALICE).json["items"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["scope"], "repository")
        path = DOCS + "/" + rows[0]["document_id"]
        self.assertEqual(self.client.delete(path, headers=ALICE).status_code, 404)
        self.assertEqual(self.client.post(path + "/reindex", headers=ALICE).status_code, 404)
        self.assertEqual(self.client.get(path, headers=BOB).status_code, 404)
        self.assertEqual(self.search(user=BOB), [])
        self.assertEqual(self.search("Prometheus Telemetry")[0]["citation"]["source"], "README.md")


class OfflineTests(unittest.TestCase):
    def setUp(self):
        self.options = ingest.Options(
            directory=".",
            host="localhost",
            port=8000,
            size=64,
            overlap=12,
            max_distance=1.3,
            readers=[],
        )

    def test_text_and_overlap(self):
        text = b"Intro\n" + b"a" * 52 + b"\n" + b"b" * 45
        for source in ("guide.md", "guide.txt"):
            chunks = ingest.split(source, text, self.options)
            self.assertEqual(len(chunks), 2)
            self.assertEqual(chunks[0][0][-12:], chunks[1][0][:12])
            self.assertEqual(chunks[1][1], {"line_start": 2, "line_end": 3})
        with self.assertRaises(ValueError):
            ingest.Options.model_validate({**self.options.model_dump(), "overlap": 64})

    def test_unreadable_and_disallowed(self):
        for name, data in [
            ("x.txt", b"  "),
            ("x.md", b"a\x00b"),
            ("x.pdf", b"not pdf"),
            ("x.md", b"%PDF-1"),
            ("x.exe", b"test"),
            ("x.txt", b"\xff"),
        ]:
            with self.assertRaises(ingest.InvalidDocument):
                ingest.split(name, data, self.options)
        for source in [".env", "../README.md", "/etc/passwd"]:
            with self.assertRaises(ingest.InvalidDocument):
                ingest.repository_file(source)

    def test_invented_citation(self):
        for answer in [
            "no evidence",
            "invented [2]",
            "invalid [0]",
            "mixed [1] [2]",
            "mixed [1] [9999999]",
            "mixed [1] [fake]",
        ]:
            result = {"answer": answer}
            retrieve.ground(result, [{"citation": {"page": 1}}])
            self.assertEqual(result, {"answer": retrieve.MISSING, "citations": []})

    def test_validation(self):

        with patch.dict(
            app.config, AI_AGENT_USER_TOKENS='{"alice":"alice-key"}', AI_AGENT_TOKEN="shared"
        ):
            for body in [
                {"query": " "},
                {"query": "x", "owner_id": "bob"},
                {"query": "x", "top_k": 21},
                {"query": "x", "top_k": True},
            ]:
                r = app.test_client().post(BASE + "/search", headers=ALICE, json=body)
                self.assertEqual(r.status_code, 400)
            r = app.test_client().get(DOCS, headers={"Authorization": "Bearer shared"})
            self.assertEqual(r.status_code, 403)
