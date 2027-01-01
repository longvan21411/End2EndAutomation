import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from services.ai_agent.agents import requirement_cases as cases
from tests.test_ai_chat import ALICE, BOB
from tests.test_requirement_conflicts import ROOT
from tests.test_requirement_stories import FAILURE, SUCCESS
from tests.test_requirement_traceability import Graph


class Cases(Graph):
    skills = (*Graph.skills, *cases.SKILLS, *cases.stories.SKILLS)

    def plan(self, lines=None, ready=True):
        self.baseline(lines or [SUCCESS, FAILURE])
        story = self.post(
            "/stories",
            {
                "profile_revision": 1,
                "members": self.members,
                "epic": "Service",
                "feature": "Authentication",
                "persona": "User",
                "need": "Sign in",
                "benefit": "Use application",
            },
        )
        if ready:
            self.post(
                "/readiness",
                {
                    "profile_revision": 1,
                    "story": story["record_id"],
                    "digest": story["digest"],
                    "rationale": "Reviewed",
                },
            )
        self.generate = {"story": story["record_id"], "profile_revision": 1}
        key = str(uuid4())
        plan = self.post("/cases", self.generate, key=key)
        self.assertEqual(plan, self.post("/cases", self.generate, key=key))
        self.review = {
            "plan": plan["record_id"],
            "digest": plan["digest"],
            "profile_revision": 1,
            "rationale": "Reviewed the oracle",
        }
        return plan


class Pure(unittest.TestCase):
    def test_duplicate_and_missing(self):
        c = {
            "id": "a",
            "source": {"revision": 1},
            "given": "client",
            "path": "failure",
            "when": "When a dependency fails",
            "then": None,
            "unknown": [],
            "exception": None,
        }
        with (
            patch("subprocess.Popen", side_effect=AssertionError),
            patch("socket.create_connection", side_effect=AssertionError),
        ):
            result = cases.derive({"criteria": [c, c], "revision": 1})
        self.assertIn("missing_oracle", result[0]["flags"])
        self.assertIn("duplicate", result[2]["flags"])
        self.assertEqual(result[1]["inputs"]["simulated_event"], c["when"])


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh")
class Integration(Cases, unittest.TestCase):
    def test_plan(self):
        plan = self.plan()
        self.assertEqual(
            {c["kind"] for c in plan["cases"]}, {"positive", "negative", "boundary", "integration"}
        )
        values = [c["inputs"] for c in plan["cases"] if c["kind"] == "boundary"]
        self.assertEqual(
            [(v["observed"], v["satisfies_bound"]) for v in values],
            [("199", True), ("200", True), ("201", False)],
        )
        path = ROOT + "/cases/" + plan["record_id"]
        self.assertEqual(self.client.get(path, headers=BOB).status_code, 404)
        self.assertEqual(self.post("/traceability", self.query)["coverage"]["planned"], 0)
        self.post("/case-reviews", self.review)
        self.post("/case-reviews", self.review, 409)
        report = self.post("/traceability", self.query)
        self.assertEqual(report["coverage"]["planned"], 2)
        self.assertEqual(report["coverage"]["verified"], 0)
        self.assertEqual(len(report["edges"]), len(plan["cases"]))
        self.edit()
        self.assertEqual(self.client.get(path, headers=ALICE).json["status"], "stale")
        self.assertEqual(self.post("/traceability", self.query)["coverage"]["planned"], 0)

    def test_incomplete(self):
        plan = self.plan(["The client shall respond quickly."], False)
        self.assertIsNone(plan["cases"][0]["expected"])
        self.post("/case-reviews", self.review, 409)
