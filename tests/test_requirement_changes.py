import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from services.ai_agent.agents import requirement_changes as rules
from tests.test_ai_chat import ALICE
from tests.test_requirement_conflicts import ROOT
from tests.test_requirement_traceability import Graph


class Compare(unittest.TestCase):
    def test_units_bounds_and_truncation(self):
        old = "The server shall respond within 2 seconds."
        self.assertEqual(
            rules.compare(old, old.replace("2 seconds", "2000 ms"))["kind"], "editorial"
        )
        self.assertEqual(rules.compare(old, old.replace("within", "under"))["kind"], "behavioral")
        self.assertEqual(rules.compare(old, "Unknown")["kind"], "uncertain")
        edges = [("a", "b"), ("b", "c"), ("c", "a")]
        self.assertTrue(rules.walk(edges, {"a"}, 2, 1)[1])
        self.assertEqual(len(rules.walk(edges, {"a"}, 2, 10)[0]), 3)


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh")
class Integration(Graph, unittest.TestCase):
    skills = (*Graph.skills, *rules.SKILLS, "user_story_generate", "acceptance_criteria_generate")

    def test_review_and_competing_changes(self):
        baseline = self.baseline(
            ["The server shall respond within 500 ms.", "The server shall log errors."]
        )
        self.link(0, self.artifact("latency"))
        self.link(0, 1)
        story = self.post(
            "/stories",
            {
                "profile_revision": 1,
                "members": self.members[1:],
                "epic": "App",
                "feature": "Logs",
                "persona": "User",
                "need": "Retry",
                "benefit": "Recover",
            },
        )
        self.edit()
        self.members[0]["revision"] = 2
        data = {
            **self.query,
            "members": self.members,
            "rationale": "Tighter limit",
            "risk": "Regression",
        }
        key = str(uuid4())
        first = self.post("/changes", data, key=key)
        self.assertEqual(first, self.post("/changes", data, key=key))
        self.assertEqual(first["impact"]["stories/" + story["record_id"]], 2)
        self.assertIn("case/latency", first["retest"])

        def decide(row, status=200, outcome="accept"):
            return self.post(
                "/change-decisions",
                {
                    "profile_revision": 1,
                    "change": row["record_id"],
                    "digest": row["digest"],
                    "outcome": outcome,
                    "rationale": "Review",
                },
                status,
            )

        decide(self.post("/changes", {**data, "nodes": 1}), 409)
        rejected = self.post("/changes", data)
        self.assertFalse(decide(rejected, outcome="reject")["drafts"])
        decide(rejected, 409)
        other = self.post("/changes", data)
        original = rules.requirement_drafts.edit

        def fail(*args):
            original(*args)
            raise rules.chat.Conflict

        with patch.object(rules.requirement_drafts, "edit", fail):
            decide(first, 409)
        self.assertEqual(decide(first)["drafts"][0]["revision"], 3)
        decide(other, 409)
        path = ROOT + "/baselines/" + baseline["record_id"]
        self.assertEqual(self.client.get(path, headers=ALICE).json, baseline)
