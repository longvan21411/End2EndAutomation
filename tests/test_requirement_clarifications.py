"""Questions, human decisions and draft lineage across independent API requests."""

import os
import subprocess
import sys
import unittest
from uuid import uuid4

from app import app
from services.ai_agent.agents import requirement_clarifications as rules
from tests.test_ai_chat import ALICE, BOB
from tests.test_requirement_conflicts import ROOT, Workspace


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh")
class Integration(Workspace, unittest.TestCase):
    skills = (*rules.SKILLS, *rules.conflicts.SKILLS)

    def start(self, **policy):
        self.profile(**policy)
        pins = self.seed(
            [
                "The server shall respond quickly.",
                "The client shall serve many requests.",
                "It shall retry.",
            ],
            1,
        )
        thread = self.post(
            "/clarifications",
            {"members": pins, "profile_revision": 1, "proposal": "Support 100 users"},
        )
        self.path = ROOT + "/clarifications/" + thread["record_id"]
        self.assertEqual(thread["questions"]["owner"], policy.get("decision_owner", "alice"))
        self.assertTrue(thread["questions"]["blocking"])
        return thread

    def decision(self, t, rule, decision="defer"):
        q = next(
            q
            for k in ("blocking", "advisory")
            for q in t["questions"][k]
            if q["evidence"].get("rule_id") == rule
        )
        return {
            "thread": t["record_id"],
            "question": q["question"],
            "expected_head": t["record_id"],
            "target": q["targets"][0],
            "decision": decision,
            "profile_revision": 1,
            "rationale": "Stakeholder review",
        }

    def test_resume_and_recheck(self):
        t = self.start()
        self.assertEqual(t["unconfirmed_proposal"], "Support 100 users")
        self.assertEqual(self.client.get(self.path, headers=ALICE).json["history"], [])
        reject = self.decision(t, "unbounded_threshold", "reject")
        rejected = self.post("/answers", reject)
        self.assertNotIn("draft", rejected)
        self.post("/answers", reject, 409)
        self.post("/answers", self.decision(t, "missing_actor"))
        accept = self.decision(t, "vague_term", "accept")
        self.post("/answers", accept, 400)
        accept.update(answer="200 ms", wording="The server shall respond within 200 ms.")
        key = str(uuid4())
        result = self.post("/answers", accept, key=key)
        self.assertEqual(result, self.post("/answers", accept, key=key))
        self.assertEqual(result["draft"]["revision"], 2)
        self.assertEqual(result["findings"][accept["target"]], [])
        self.assertIn("recheck", result)
        self.post("/answers", accept, 409)
        subprocess.run(
            [
                sys.executable,
                "-c",
                """
import sys
from tests.test_requirement_clarifications import Integration, ALICE
case=Integration("test_resume_and_recheck")
case.setUp()
try:
    result=case.client.get(sys.argv[1],headers=ALICE)
    assert result.status_code==200, result.text
    assert result.json["history"][-1]["draft"]["revision"]==2
    states={q["state"] for k in ("blocking","advisory") for q in result.json["questions"][k]}
    assert {"deferred","resolved","rejected_proposal"}<=states
finally:
    case.doCleanups()
""",
                self.path,
            ],
            check=True,
            timeout=40,
        )
        self.client = app.test_client()
        restored = self.client.get(self.path, headers=ALICE).json
        self.assertEqual(
            [d["decision"] for d in restored["history"]], ["reject", "defer", "accept"]
        )
        self.assertEqual(restored["history"][-1]["answer"], "200 ms")
        self.assertTrue(restored["history"][-1]["actor"])
        self.assertEqual(self.client.get(self.path, headers=BOB).status_code, 404)
        self.assertEqual(
            self.client.get(self.path.replace("/cfw/", "/fleat/"), headers=ALICE).status_code, 404
        )
        self.configure(skills=["requirement_review", "requirement_extract"])
        self.assertEqual(self.client.get(self.path, headers=ALICE).status_code, 403)

    def test_denied(self):
        thread = self.start(decision_owner="bob")
        self.post("/answers", self.decision(thread, "missing_actor"), 403)
