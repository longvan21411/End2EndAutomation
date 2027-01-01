"""Authorized, versioned traceability fixtures."""

import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from app import app
from services.ai_agent.agents import requirement_traceability as trace
from tests.test_ai_chat import ALICE, BOB
from tests.test_requirement_conflicts import ROOT
from tests.test_requirement_specifications import Specification


class Graph(Specification):
    skills = (*Specification.skills, *trace.SKILLS)

    def baseline(self, lines=None):
        self.start(lines)
        review = self.post("/reviews", self.approve, 200, BOB)
        frozen = self.post("/baselines", {**self.ref, "approval": review["record_id"], "name": "A"})
        self.query = {"baseline": frozen["record_id"], "profile_revision": 1}
        self.catalog = []
        self.enterContext(patch.dict(app.config, AI_REQUIREMENT_EVIDENCE="[]"))
        return frozen

    def artifact(self, key, kind="case", **extra):
        data = {
            "key": key,
            "kind": kind,
            "revision": "1",
            "digest": "a" * 64,
            "project": "cfw",
            "subjects": ["alice"],
            **extra,
        }
        self.catalog.append(data)
        app.config["AI_REQUIREMENT_EVIDENCE"] = json.dumps(self.catalog)
        return data

    def link(self, index, item, **kwargs):
        data = {
            "profile_revision": 1,
            "rationale": "Checked fixture",
            "source": self.members[index],
        }
        if isinstance(item, int):
            data.update(relation="requires", target=self.members[item])
        else:
            data.update(relation=item["kind"], artifact=item["key"], digest=item["digest"])
        return self.post("/links", data, **kwargs)

    def git(self):
        profiles = json.loads(app.config["AI_USER_AGENTS"])
        for p in profiles:
            p["skills"]["git"] = ["git_file_read"]
        app.config["AI_USER_AGENTS"] = json.dumps(profiles)
        policy = SimpleNamespace(paths=["*"], refs=["main"], options=["source"])
        self.adapter = Mock(operations=["git_file_read"])
        self.adapter.resolve.return_value = "b" * 40
        self.adapter.file.return_value = b"first\nsecond"
        self.assigned = self.enterContext(patch.object(trace.connections, "assigned"))
        self.assigned.side_effect = lambda *a, **k: iter(
            [(policy, self.adapter, ["git_file_read"])]
        )
        return self.artifact(
            "code",
            "commit",
            repository=str(uuid4()),
            ref="main",
            path="demo.py",
            start=1,
            end=2,
            revision="b" * 40,
        )


class Counts(unittest.TestCase):
    def test_empty(self):
        self.assertFalse(trace.coverage(set(), [], None)["available"])


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh")
class Integration(Graph, unittest.TestCase):
    def test_shared_and_orphan(self):
        self.baseline(
            [
                "The server shall log errors.",
                "The client shall show errors.",
                "The service shall store requests.",
            ]
        )
        item = self.artifact("shared")
        key = str(uuid4())
        self.assertEqual(self.link(0, item, key=key), self.link(0, item, key=key))
        self.link(1, item)
        self.link(0, 1)
        self.link(1, 0)
        result = self.post("/traceability", self.query)
        self.assertEqual(len(result["edges"]), 4)
        self.assertEqual(
            result["coverage"],
            {
                "eligible": 3,
                "linked": 2,
                "planned": 2,
                "verified": 0,
                "missing": [self.members[2]["requirement_id"]],
                "available": True,
            },
        )
        back = self.post("/traceability", {**self.query, "reverse": "case/shared"})
        self.assertEqual(len(back["edges"]), 2)
        self.post("/traceability", self.query, 404, BOB)
        other = ROOT.replace("/cfw/", "/fleat/") + "/traceability"
        self.assertEqual(
            self.client.post(
                other, json={**self.query, "profile_revision": 0}, headers=ALICE
            ).status_code,
            404,
        )
        self.edit()
        self.assertEqual(self.post("/traceability", self.query)["coverage"]["planned"], 1)

    def test_repository_access(self):
        self.baseline()
        code = self.git()
        edge = self.link(0, code)
        self.adapter.resolve.return_value = "c" * 40
        self.assertTrue(self.post("/traceability", self.query)["edges"][0]["stale"])
        self.assigned.side_effect = lambda *a, **k: iter(())
        self.post("/traceability", {**self.query, "link": edge["record_id"]}, 404)
        self.post("/traceability", {**self.query, "reverse": "commit/code"}, 404)
        result = self.post("/traceability", {**self.query, "export": True})
        self.assertNotIn("demo.py", str(result))
        self.assertTrue(result["partial"])
        self.assertEqual(result["edges"], [])
