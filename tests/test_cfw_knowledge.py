import io
import json
import os
import unittest
from unittest.mock import patch
from uuid import UUID, uuid4

from app import app
from services.ai_agent.rag import ingest, retrieve
from services.ai_agent.rag import project_knowledge as knowledge
from services.ai_agent.storage.database import connect
from tests.test_ai_chat import ALICE, BASE, BOB
from tests.test_ai_rag import Integration as _Rag
from tests.test_cfw_policy import Fixture


class Ranking(unittest.TestCase):
    def test_lexical(self):
        self.assertEqual(knowledge.normalize(" Ａß "), "ass")
        self.assertEqual(knowledge.fuse(["B", "A", "A"], ["A", "B"]), ["A", "B"])
        with self.assertRaises(ValueError):
            knowledge.Publish(
                configuration_version="a" * 64,
                intent="propose",
                expected_revision=0,
                document_id=str(uuid4()),
                document_revision=1,
                category="overview",
                authority="test",
                audience="owner",
                expires_at="2000-01-01T00:00:00Z",
            )


class Corpus(Fixture):
    upload = _Rag.upload

    def seed(self, category="overview", text="CFW-42 status is approved.", keep=False):
        self.name = uuid4().hex + ".md"
        self.doc = self.upload(text.encode(), self.name)
        self.did = self.doc["document_id"]
        self.configure([UUID(self.did)])
        self.activate(sorted(knowledge.policy.ACTIONS))
        self.body = {
            "document_id": self.did,
            "document_revision": 1,
            "expected_revision": 0,
            "category": category,
            "authority": "Synthetic owner",
            "audience": "owner",
            "expires_at": "2099-01-01T00:00:00Z",
        }
        self.reviewed("sources", self.body)
        if not keep:
            self.addCleanup(self.client.delete, BASE + "/documents/" + self.did, headers=ALICE)

    def withdraw(self, revision=1):
        self.reviewed("sources/" + self.did, {"expected_revision": revision}, "DELETE")


del _Rag


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use check-ai-rag")
class Knowledge(Corpus, unittest.TestCase):
    def test_shared_filename(self):
        from services.ai_agent.agents import registry

        self.project = "cfw_isolation"
        self.base = BASE + "/agents/cfw_isolation/expert/"
        self.seed(text="CANARY-123 restricted evidence")
        other = self.client.post(
            BASE + "/documents",
            headers=BOB,
            data={"file": (io.BytesIO(b"CANARY-456 Fleet only"), self.name)},
        )
        self.assertEqual(other.status_code, 201)
        other_id = other.json["document_id"]
        self.addCleanup(self.client.delete, BASE + "/documents/" + other_id, headers=BOB)
        fleet = registry.FLEAT.model_copy(
            update={"id": "fleat_isolation", "documents": [*self.agent.documents, UUID(other_id)]}
        )
        app.config["AI_USER_AGENTS"] = json.dumps(
            [a.model_dump(mode="json") for a in (self.agent, fleet)]
        )
        body = {"query": "CANARY-123"}
        self.assertTrue(self.call("search", body)["items"])
        self.base = BASE + "/agents/fleat_isolation/expert/"
        self.version = fleet.configuration_version
        self.activate(["sources.search", "sources.publish"])
        app.config["AI_AGENT_ADMINS"] = "alice,bob"
        other_body = {**self.body, "document_id": other_id}
        proposed = self.call("sources", {**other_body, "intent": "propose"}, BOB)
        pin = {**other_body, "decision_id": proposed["decision_id"]}
        self.call("sources", {**pin, "intent": "approve"})
        self.call("sources", {**pin, "intent": "apply"}, BOB)
        self.assertFalse(self.call("search", body)["items"])
        fleet_hits = self.call("search", {"query": "CANARY-456"}, BOB)["items"]
        self.assertEqual([h["excerpt"] for h in fleet_hits], ["CANARY-456 Fleet only"])
        self.assertNotIn("CANARY-123", str(self.call("search", body, BOB)))
        self.activate([], 1)
        self.base = BASE + "/agents/cfw_isolation/expert/"
        self.version = self.agent.configuration_version
        self.withdraw()
        self.activate([], 1)

    def test_publish(self):
        self.seed()
        body = {"query": "CFW-42"}
        self.assertFalse(self.call("search", body, BOB)["items"])
        self.assertFalse(self.call("search", {**body, "category": "api"})["items"])
        with patch.object(retrieve, "search", side_effect=ingest.Unavailable):
            self.assertEqual(
                self.call("search", body)["items"][0]["citation"]["document_id"], self.did
            )
        self.assertTrue(
            self.upload(b"CFW-42 status is approved.", "duplicate.md", 200)["duplicate"]
        )
        with patch.object(retrieve.Chroma, "write", side_effect=ingest.Unavailable):
            self.upload(b"CFW-42 new", self.name, 503)
        self.assertTrue(self.call("search", body)["items"])
        revised = self.upload(b"CFW-42 new", self.name, 200)
        self.assertFalse(self.call("search", body)["items"])
        self.reviewed(
            "sources",
            {**self.body, "expected_revision": 1, "document_revision": revised["revision"]},
        )
        sid = self.client.post(
            BASE + "/sessions", headers=ALICE, json={"agent_id": self.project}
        ).json["session_id"]

        def ask():
            return self.client.post(
                BASE + "/chat", headers=ALICE, json={"session_id": sid, "message": "CFW-42"}
            )

        reply = ask()
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertIn("CFW-42 new", reply.json["answer"])
        self.factory.assert_not_called()
        withdraw = self.reviewed("sources/" + self.did, {"expected_revision": 2}, "DELETE", False)
        rank = knowledge.rank

        def interrupt(*args, **kwargs):
            result = rank(*args, **kwargs)
            self.call("sources/" + self.did, withdraw, method="DELETE")
            return result

        with patch.object(knowledge, "rank", interrupt):
            response = ask()
            self.assertNotIn("CFW-42 new", response.text)
        self.assertFalse(self.call("search", body)["items"])
        self.assertEqual(self.client.get(BASE + "/sessions/" + sid, headers=ALICE).status_code, 403)

    def test_before_restart(self):
        self.project = "restart_project"
        self.base = BASE + "/agents/" + self.project + "/expert/"
        self.seed(text="Synthetic XYZ-42 retained native", keep=True)
        self.withdraw()


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use check-ai-rag")
class Restart(Fixture, unittest.TestCase):
    def test_restart(self):
        self.project = "restart_project"
        self.base = BASE + "/agents/" + self.project + "/expert/"
        with connect(app.config["AI_DATABASE"]) as db:
            did = db.execute(
                "SELECT document_id FROM ai_project_sources WHERE project=%s AND withdrawn",
                (self.project,),
            ).fetchone()["document_id"]
        self.configure([did])
        self.assertFalse(self.call("search", {"query": "XYZ-42"})["items"])
        self.client.delete(BASE + "/documents/" + str(did), headers=ALICE)
