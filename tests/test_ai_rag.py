import io
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from langchain_core.messages import AIMessage

from app import app
from services.ai_agent.rag import ingest, retrieve
from services.ai_agent.rag.embeddings import Chroma, embed_with_usage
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

    def test_project_sources(self):
        from services.ai_agent.agents.registry import CFW

        docs = [
            self.upload(f"CFW release status is {value}".encode(), value + ".txt")
            for value in ("approved", "private")
        ]
        try:
            profile = CFW.model_dump(mode="json")
            profile["documents"] = [docs[0]["document_id"]]
            app.config["AI_AGENT_ADMINS"] = "alice"
            invalid = {
                **profile,
                "id": "bad_scope",
                "skills": {**profile["skills"], "research": ["repository"]},
            }
            response = self.client.post(
                BASE + "/agents",
                headers=ALICE,
                json={"profile": invalid, "revision": 0, "enabled": True},
            )
            self.assertEqual(response.status_code, 400, response.text)
            app.config["AI_USER_AGENTS"] = json.dumps([profile])
            listed = self.client.get(DOCS, headers=ALICE).json["items"]
            assignments = {d["document_id"]: d["projects"] for d in listed}
            self.assertEqual(assignments[docs[0]["document_id"]], [CFW.name])
            self.assertEqual(assignments[docs[1]["document_id"]], [])
            ids = {d["document_id"]: d["project_ids"] for d in listed}
            self.assertEqual(ids[docs[0]["document_id"]], ["cfw"])
            self.assertEqual(ids[docs[1]["document_id"]], [])
            invoke = self.factory.return_value.invoke
            invoke.return_value = AIMessage(content="Approved [1].")
            for user in (ALICE, BOB):
                for path in ("/agents", "/agents/management"):
                    catalog = self.client.get(BASE + path, headers=user).json
                    project = next(a for a in catalog["user"] if a["id"] == "cfw")
                    self.assertEqual(
                        project["available_sources"], ["knowledge"] if user == ALICE else []
                    )
                sid = self.client.post(
                    BASE + "/sessions", headers=user, json={"agent_id": "cfw"}
                ).json["session_id"]
                self.addCleanup(self.client.delete, BASE + "/sessions/" + sid, headers=user)
                reply = self.client.post(
                    BASE + "/chat",
                    headers=user,
                    json={"message": "CFW release status", "session_id": sid},
                )
                self.assertEqual(reply.status_code, 200, reply.text)
                ids = [ref["document_id"] for ref in reply.json["citations"]]
                self.assertEqual(ids, profile["documents"] if user == ALICE else [])
            invoke.assert_called_once()
            messages = invoke.call_args.args[0]
            self.assertIn(CFW.instructions, messages[0].content)
            self.assertIn("approved", messages[-1].content)
            self.assertNotIn("private", messages[-1].content)
            trial = self.client.post(
                BASE + "/agents/playground",
                headers={**ALICE, "Idempotency-Key": "project-playground"},
                json={
                    "agent_id": "test_cfw",
                    "prompt": "CFW release status",
                    "creating": True,
                    "draft": {
                        "profile": {**profile, "id": "test_cfw"},
                        "enabled": False,
                        "revision": 0,
                    },
                },
            )
            self.assertEqual(trial.status_code, 200, trial.text)
            run = trial.json
            self.addCleanup(
                self.client.delete, BASE + "/sessions/" + run["session_id"], headers=ALICE
            )
            self.assertEqual(run["status"], "completed")
            self.assertIn("approved", run["evidence"][0]["excerpt"])
            self.assertNotIn("private", str(run["evidence"]))
            self.assertTrue(any(r["provider"] == "MiniLM" and r["total"] > 0 for r in run["usage"]))
            recorded = self.client.get(
                BASE + "/workflows/" + run["workflow_id"], headers=ALICE
            ).json
            self.assertEqual(
                [r["document_id"] for r in recorded["result"]["citations"]], profile["documents"]
            )
            self.assertNotIn("private", invoke.call_args.args[0][-1].content)
            # A Playground snapshot must not become a rollback target.
            base = BASE + "/agents"
            profile["id"] = "test_cfw"
            change = {"profile": profile, "enabled": False, "revision": 0}
            self.assertEqual(self.client.post(base, headers=ALICE, json=change).status_code, 201)
            path = base + "/test_cfw"
            self.assertEqual(
                len(self.client.get(path + "/versions", headers=ALICE).json["items"]), 1
            )
            change["revision"] = 1
            profile["documents"] = []
            self.assertEqual(self.client.put(path, headers=ALICE, json=change).status_code, 200)
            app.config["AI_AGENT_ADMINS"] = "bob"
            result = self.client.post(
                path + "/restore", headers=BOB, json={"revision": 2, "target": 1}
            )
            self.assertEqual(result.status_code, 403)
            self.assertEqual(len(self.client.get(path + "/versions", headers=BOB).json["items"]), 2)
        finally:
            for doc in docs:
                self.client.delete(DOCS + "/" + doc["document_id"], headers=ALICE)

    def test_upload(self):
        # Two special tokens per chunk. Exclude padding and truncate the longer input.
        _, tokens = embed_with_usage(["hello", "hello " * 300])
        self.assertEqual(tokens, 3 + 256)
        self.upload(b"bad", "bad.pdf", 400)
        self.upload(b"text", "../escape.txt", 400)
        self.upload(b"bad", "x.exe", 415)
        doc = self.upload(SAMPLE.read_bytes(), SAMPLE.name)
        self.upload(SAMPLE.read_bytes(), "copy.md", 400)
        copy = self.upload(SAMPLE.read_bytes(), "copy.pdf", 200)
        self.assertTrue(copy.pop("duplicate"))
        self.assertEqual(copy, doc)
        self.assertEqual([c["ordinal"] for c in doc["preview"]], [0, 1, 2])
        self.assertEqual(doc["preview"][0]["locator"]["page"], 1)
        self.assertTrue(doc["preview"][0]["excerpt"])
        self.assertGreater(doc["chunk_count"], 2)
        self.assertGreater(doc["embedding_tokens"], 0)
        self.assertLessEqual(doc["embedding_tokens"], 256 * doc["chunk_count"])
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
        self.assertEqual(
            r.json["retrieval"]["searches"][0]["storage"],
            {"embedding_dimensions": 384, "chroma_candidates": 1, "postgres_matches": 1},
        )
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
        rebuilt = self.client.post(path + "/reindex", headers=ALICE).json
        self.assertEqual(rebuilt["revision"], 2)
        self.assertEqual(rebuilt["preview"], self.client.get(path, headers=ALICE).json["preview"])
        with patch.object(Chroma, "write", side_effect=ingest.Unavailable):
            self.assertEqual(self.client.post(path + "/reindex", headers=ALICE).status_code, 503)
        failed = self.client.get(path, headers=ALICE).json
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["preview"], rebuilt["preview"])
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
        self.assertEqual(new["preview"][0]["excerpt"], "zebra habitat in Africa")
        self.assertEqual(new["preview"][0]["locator"]["line_start"], 1)
        self.assertNotIn("preview", self.client.get(DOCS, headers=ALICE).json["items"][0])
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
