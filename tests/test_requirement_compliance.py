"""Runtime claims need current reviewed cases and trusted observations for the chosen build."""

import os
import unittest
from uuid import uuid4

from services.ai_agent.agents import requirement_compliance as compliance
from tests.test_ai_chat import BOB
from tests.test_requirement_cases import Cases


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh")
class Integration(Cases, unittest.TestCase):
    skills = (*Cases.skills, *compliance.SKILLS)

    def evidence(self, key, case, build, outcome):
        item = self.artifact(
            key,
            "run",
            case=case["key"],
            case_digest=case["digest"],
            observed="2020-01-01T00:00:00Z",
            expires="2099-01-01T00:00:00Z",
            build=build,
            environment="isolated",
            outcome=outcome,
        )
        self.link(0, item)

    def check(self, build, expected):
        result = self.post("/compliance", {**self.query, "build": build})
        self.assertFalse(result["release_authorized"])
        item = next(
            r
            for r in result["assessments"]
            if r["requirement_id"] == self.members[0]["requirement_id"]
        )
        self.assertEqual(item["revision"], 1)
        self.assertEqual(item["status"], expected, item)
        return result, item

    def test_matrix(self):
        self.baseline()
        code = self.git()
        self.link(0, code)
        _, item = self.check("B", "insufficient")
        cite = item["citations"][0]["evidence"]
        self.assertEqual((cite["path"], cite["start"], cite["end"]), ("demo.py", 1, 2))
        case = self.artifact("reviewed")
        self.link(0, case)
        self.evidence("pass", case, "B", "passed")
        self.evidence("fail", case, "C", "failed")
        self.evidence("gap", case, "D", "unavailable")
        passed, item = self.check("B", "supported")
        self.assertIn("pass", [e["evidence"]["key"] for e in item["citations"]])
        self.check("C", "contradicted")
        self.check("other", "insufficient")
        self.assertIn("runner_unavailable", self.check("D", "insufficient")[1]["gaps"])
        self.post("/compliance", {**self.query, "build": "B"}, 404, BOB)
        decision = {
            **self.query,
            "build": "B",
            "digest": passed["digest"],
            "decision": "acknowledge",
            "rationale": "Read the observations",
        }
        key = str(uuid4())
        review = self.post("/verification", decision, key=key)
        self.assertEqual(review, self.post("/verification", decision, key=key))
        self.assertEqual(len(self.check("B", "supported")[0]["reviews"]), 1)
        self.adapter.resolve.return_value = "d" * 40
        self.check("B", "stale")
        self.assigned.side_effect = lambda *a, **k: iter(())
        hidden, _ = self.check("B", "insufficient")
        self.assertNotIn("demo.py", str(hidden))
        self.assertFalse(hidden["reviews"])
        self.post("/verification", decision, 409, key=key)

    def test_all_generated_cases_required(self):
        plan = self.plan()
        self.post("/case-reviews", self.review)
        required = [c for c in plan["cases"] if c["source"] == self.members[0]]
        for i, c in enumerate(required):
            self.check("A", "insufficient")
            self.artifact(c["key"], digest=c["digest"])
            self.evidence(f"run-{i}", c, "A", "passed")
        self.check("A", "supported")
        self.evidence("conflicting", required[0], "A", "failed")
        self.check("A", "contradicted")
