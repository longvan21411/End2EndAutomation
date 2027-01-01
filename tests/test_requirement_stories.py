"""Traceable Gherkin proposals and independent story review."""

import os
import unittest
from uuid import uuid4

from services.ai_agent.agents import requirement_stories as rules
from tests.test_ai_chat import ALICE, BOB
from tests.test_requirement_conflicts import ROOT, Workspace

SUCCESS = "When a request arrives, the server shall respond within 200 ms unless offline."
FAILURE = "When authentication fails, the server shall return an error."


class Criteria(unittest.TestCase):
    def test_boundaries_and_unknowns(self):
        row = {
            "requirement_id": str(uuid4()),
            "revision": 1,
            "wording": SUCCESS.replace("within", "less than"),
        }
        outcome, boundary = rules.scenarios(row, "story")
        self.assertEqual(boundary["at_limit"], "excluded")
        self.assertEqual(boundary["boundary"], "less than 200 ms")
        self.assertEqual(outcome["when"], "When a request arrives")
        self.assertEqual(outcome["exception"], "unless offline.")
        row["wording"] = "The client shall respond quickly."
        (issue,) = rules.scenarios(row, "story")
        self.assertIn("trigger", issue["unknown"])
        self.assertIn("observable_outcome", issue["unknown"])
        self.assertNotIn("boundary", issue)
        row["wording"] = "When a request arrives, the server shall return a result within TBD ms."
        (unresolved,) = rules.scenarios(row, "story")
        self.assertIn("placeholder", unresolved["unknown"])


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh")
class Integration(Workspace, unittest.TestCase):
    skills = (*rules.SKILLS, *rules.conflicts.SKILLS)

    def start(self, lines):
        self.profile()
        pins = self.seed(lines, 1)
        self.body = {
            "profile_revision": 1,
            "members": pins,
            "epic": "Account access",
            "feature": "Authentication",
            "persona": "Operator",
            "need": "Sign in",
            "benefit": "Access assigned tasks",
        }
        return self.post("/stories", self.body)

    def review(self, story, code=200):
        return self.post(
            "/readiness",
            {
                "profile_revision": 1,
                "story": story["record_id"],
                "digest": story["digest"],
                "rationale": "Checked against both obligations",
            },
            code,
        )

    def test_lifecycle(self):
        story = self.start([SUCCESS, FAILURE])
        criteria = story["criteria"]
        self.assertEqual({c["path"] for c in criteria}, {"success", "boundary", "failure"})
        self.assertEqual(len({c["id"] for c in criteria}), 3)
        for c in criteria:
            source = next(
                r for r in story["members"] if r["requirement_id"] == c["source"]["requirement_id"]
            )
            self.assertEqual(c["then"], source["wording"])
            self.assertEqual(c["source"]["revision"], source["revision"])
        self.assertFalse(story["unknown"], criteria)
        self.review(story)
        path = ROOT + "/stories/" + story["record_id"]
        self.assertEqual(self.client.get(path, headers=ALICE).json["state"], "ready")
        self.assertEqual(self.client.get(path, headers=BOB).status_code, 404)
        self.assertEqual(
            self.client.get(path.replace("/cfw/", "/fleat/"), headers=ALICE).status_code, 404
        )
        rid = self.body["members"][0]["requirement_id"]
        res = self.client.put(
            ROOT + "/drafts/" + rid,
            headers={**ALICE, "Idempotency-Key": str(uuid4())},
            json={
                "profile_revision": 1,
                "expected_revision": 1,
                "wording": SUCCESS.replace("200", "300"),
            },
        )
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(self.client.get(path, headers=ALICE).json["state"], "review_required")
        self.review(story, 409)
        self.body["members"][0]["revision"] = 2
        edit = {**self.body, "previous": story["record_id"]}
        key = str(uuid4())
        changed = self.post("/stories", edit, key=key)
        self.assertEqual(self.post("/stories", edit, key=key), changed)
        self.assertEqual(changed["story_id"], story["story_id"])
        self.assertEqual(changed["proposal"]["feature_id"], story["proposal"]["feature_id"])
        self.assertIn("Operator", changed["proposal"]["story"])
        boundary = next(c for c in changed["criteria"] if c["path"] == "boundary")
        self.assertEqual(boundary["at_limit"], "included")
        self.assertEqual(boundary["boundary"], "within 300 ms")
        self.assertEqual(changed["revision"], 2)
        self.assertEqual(changed["state"], "draft")
        self.post("/stories", edit, 409)
        self.review(changed)
        updated = self.post(
            "/stories", {**self.body, "previous": changed["record_id"], "benefit": "Open tasks"}
        )
        self.assertEqual(updated["revision"], 3)
        self.assertEqual(updated["state"], "draft")
        self.configure(skills=["requirement_review", "requirement_extract"])
        self.assertEqual(self.client.get(path, headers=ALICE).status_code, 403)

    def test_incomplete_and_invented(self):
        story = self.start(["The client shall respond quickly."])
        self.assertIn("failure", story["unknown"])
        self.review(story, 409)
        self.post("/stories", {**self.body, "members": []}, 400)
        self.post("/stories", {**self.body, "criteria": [{"then": "within 10 ms"}]}, 400)
        self.post(
            "/stories",
            {**self.body, "members": [{"requirement_id": str(uuid4()), "revision": 1}]},
            404,
        )
