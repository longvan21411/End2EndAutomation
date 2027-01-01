import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from services.ai_agent.agents import project_architecture as architecture
from tests.test_ai_chat import ALICE, BOB
from tests.test_cfw_knowledge import Corpus


def node(key, kind):
    return {"id": key, "kind": kind, "responsibility": key + " role", "ordinal": 0}


def edge(a, b):
    return {
        "origin": a,
        "target": b,
        "relation": "calls",
        "rationale": "Reduce latency.",
        "ordinal": 0,
    }


class Traversal(unittest.TestCase):
    def test_walk(self):
        links = [edge("a", "b"), edge("b", "c"), edge("a", "d"), edge("d", "c"), edge("c", "a")]
        self.assertEqual(architecture.walk("a", links, 1)[0], {"a", "b", "d"})
        self.assertEqual(architecture.walk("c", links, 1)[0], {"c", "a"})
        self.assertEqual(architecture.walk("a", links, 4), ({"a", "b", "c", "d"}, links, False))
        self.assertEqual(architecture.walk("x", links, 4), ({"x"}, [], False))
        self.assertTrue(architecture.walk("a", links, 4, 2)[2])
        for edges in [[edge("a", "a")], [edge("a", "b")] * 2, [edge("a", "z")]]:
            with self.assertRaises(ValueError):
                architecture.Map(
                    configuration_version="a" * 64,
                    intent="propose",
                    document_id=str(uuid4()),
                    binding_revision=1,
                    expected_revision=0,
                    nodes=[node("a", "client"), node("b", "service")],
                    edges=edges,
                )


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use check-ai-rag")
class Components(Corpus, unittest.TestCase):
    def read(self, path="", actor=ALICE, status=200, extra=""):
        reply = self.client.get(
            self.base + "components" + path + "?configuration_version=" + self.version + extra,
            headers=actor,
        )
        self.assertEqual(reply.status_code, status, reply.text)
        return reply.json

    def test_decisions(self):
        self.seed("architecture", "ui role. api role. db role. Reduce latency. HTTP.")
        body = {
            "document_id": self.did,
            "binding_revision": 1,
            "expected_revision": 0,
            "nodes": [
                node("ui", "client"),
                {**node("api", "service"), "interfaces": ["HTTP"]},
                node("db", "store"),
            ],
            "edges": [edge("ui", "api"), edge("api", "db"), edge("db", "ui")],
        }
        self.reviewed("components/proposals", body)
        self.assertEqual(len(self.read()["result"]["items"]), 3)
        self.assertFalse(self.read(actor=BOB)["result"]["items"])
        self.read("/ui", BOB, 404)
        self.read("/ui", extra="&depth=5", status=400)
        data = self.read("/ui", extra="&depth=2&revision=1")
        self.assertEqual(len(data["result"]["edges"]), 3)
        self.assertTrue(data["gaps"])
        self.assertEqual(data["evidence"][0]["document_id"], self.did)
        self.assertEqual({e["ordinal"] for e in data["result"]["edges"]}, {0})
        self.reviewed("components/proposals", {**body, "expected_revision": 1, "edges": []})
        self.read("/ui", extra="&revision=1", status=409)
        self.assertEqual(len(self.read("/ui")["result"]["items"]), 1)
        self.reviewed("components/proposals", {**body, "expected_revision": 2})
        self.assertEqual(len(self.read("/ui")["result"]["edges"]), 1)
        pin = self.reviewed("sources/" + self.did, {"expected_revision": 1}, "DELETE", False)
        chunks = architecture.chunks

        def interrupt(*args):
            result = chunks(*args)
            self.call("sources/" + self.did, pin, method="DELETE")
            return result

        with patch.object(architecture, "chunks", interrupt):
            self.read("/ui", status=409)
        self.assertFalse(self.read()["result"]["items"])
        self.read("/ui", status=404)

    def test_disagreement_and_project_scope(self):
        from uuid import UUID

        from tests.test_ai_chat import BASE

        self.seed("architecture", "ui role.")
        second = self.upload(b"Second view.", "alternate.md")["document_id"]
        self.addCleanup(self.client.delete, BASE + "/documents/" + second, headers=ALICE)
        self.configure([UUID(self.did), UUID(second)])
        self.activate(sorted(architecture.policy.ACTIONS), 1)
        self.reviewed("sources", {**self.body, "document_id": second})
        first = {
            "expected_revision": 0,
            "binding_revision": 1,
            "document_id": self.did,
            "nodes": [node("ui", "client")],
            "edges": [],
        }
        self.reviewed("components/proposals", first)
        self.reviewed(
            "components/proposals",
            {
                **first,
                "document_id": second,
                "nodes": [{**node("ui", "service"), "responsibility": "Second view."}],
            },
        )
        self.read("/ui", status=409)
        scoped = self.read("/ui", extra="&document_id=" + self.did)
        self.assertIn("Conflicting declarations for ui", scoped["gaps"])
        self.assertNotIn("Second view.", str(scoped))
        self.withdraw()
        self.assertNotIn("Conflicting declarations for ui", self.read("/ui")["gaps"])
        self.project = "fleat_map"
        self.base = BASE + "/agents/fleat_map/expert/"
        self.configure([UUID(self.did), UUID(second)])
        self.activate(sorted(architecture.policy.ACTIONS))
        self.reviewed("sources", {**self.body, "document_id": second})
        self.read("/ui", status=404)
        self.assertFalse(self.read()["result"]["items"])
