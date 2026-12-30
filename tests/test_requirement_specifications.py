"""Protected independent review and atomic baseline snapshots."""

import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

from app import app
from services.ai_agent.agents import requirement_specifications as rules
from services.ai_agent.storage import requirement_records as records
from services.ai_agent.storage.database import connect
from tests.test_ai_chat import ALICE, BOB
from tests.test_requirement_conflicts import ROOT, Workspace


class Specification(Workspace):
    skills = (*rules.SKILLS, *rules.conflicts.SKILLS)

    def start(self, lines=None):
        self.profile()
        self.members = self.seed(
            lines
            or [
                "The server shall respond within 200 ms.",
                "The server shall return an error when authentication fails.",
            ],
            1,
        )
        self.body = {
            "members": self.members,
            "profile_revision": 1,
            "reviewer": "bob",
            "goal": "Reliable sign-in",
            "scope": "Client API",
        }
        packet = self.post("/specifications", self.body)
        self.ref = {
            "packet": packet["record_id"],
            "digest": packet["digest"],
            "profile_revision": 1,
        }
        self.approve = {
            **self.ref,
            "outcome": "approve",
            "rationale": "Reviewed the selected evidence",
        }
        return packet

    def edit(self):
        rid = self.members[0]["requirement_id"]
        res = self.client.put(
            ROOT + "/drafts/" + rid,
            headers={**ALICE, "Idempotency-Key": str(uuid4())},
            json={
                "profile_revision": 1,
                "expected_revision": 1,
                "wording": "The server shall respond within 300 ms.",
            },
        )
        self.assertEqual(res.status_code, 200, res.text)


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh")
class Integration(Specification, unittest.TestCase):
    def test_review_freeze_and_history(self):
        packet = self.start()
        repeat = self.post("/specifications", self.body)
        self.assertEqual(packet["digest"], repeat["digest"])
        self.assertEqual(packet["srs"], repeat["srs"])
        path = ROOT + "/specifications/" + packet["record_id"]
        self.assertEqual(self.client.get(path, headers=BOB).json, packet)
        self.assertEqual(
            self.client.get(path.replace("/cfw/", "/fleat/"), headers=BOB).status_code, 404
        )
        self.post("/reviews", self.approve, 403)
        self.post("/reviews", {**self.approve, "digest": "0" * 64}, 409, BOB)
        key = str(uuid4())
        review = self.post("/reviews", self.approve, 200, BOB, key)
        for user in (ALICE, BOB):
            decision = self.client.get(path + "/review", headers=user)
            self.assertEqual(decision.json["record_id"], review["record_id"])
            self.assertTrue(decision.json["reviewed_at"])
        self.assertEqual(review, self.post("/reviews", self.approve, 200, BOB, key))
        self.post("/reviews", self.approve, 409, BOB)
        body = {**self.ref, "approval": review["record_id"], "name": "release-one"}
        original = records.freeze

        def revoke(*args):
            result = original(*args)
            self.configure(skills=["requirement_review", "requirement_extract"])
            return result

        with patch.object(records, "freeze", revoke):
            self.post("/baselines", body, 403)
        self.configure()
        with connect(app.config["AI_DATABASE"]) as db:
            self.assertIsNone(
                db.execute(
                    """SELECT 1 FROM ai_req_records WHERE kind='baselines'
                AND receipt->>'packet'=%s""",
                    (packet["record_id"],),
                ).fetchone()
            )
        frozen = self.post("/baselines", body)
        self.post("/baselines", body, 409)
        self.edit()
        url = ROOT + "/baselines/" + frozen["record_id"]
        self.assertEqual(self.client.get(url, headers=ALICE).json, frozen)
        self.assertEqual(self.client.get(url, headers=BOB).status_code, 404)
        self.post("/reviews", {**self.approve, "packet": repeat["record_id"]}, 409, BOB)

    def test_blocked_rejection(self):
        packet = self.start(["It shall respond quickly."])
        self.assertTrue(packet["blocked"])
        self.post("/reviews", self.approve, 409, BOB)
        rejection = self.post("/reviews", {**self.approve, "outcome": "reject"}, 200, BOB)
        self.post(
            "/baselines", {**self.ref, "approval": rejection["record_id"], "name": "bad"}, 409
        )

    def test_placeholder_blocks_with_named_actor(self):
        packet = self.start(["The server shall respond within TBD ms."])
        self.assertTrue(packet["open_questions"]["blocking"])
        self.post("/reviews", self.approve, 409, BOB)

    def test_withdrawal_serializes(self):
        packet = self.start()
        original = records.review

        def compete(*args):
            with ThreadPoolExecutor(1) as pool:
                res = pool.submit(
                    app.test_client().delete, ROOT + self.source, headers=ALICE
                ).result(8)
                self.assertEqual(res.status_code, 409, res.text)
            return original(*args)

        with patch.object(records, "review", compete):
            self.post("/reviews", self.approve, 200, BOB)
        self.assertEqual(self.client.delete(ROOT + self.source, headers=ALICE).status_code, 204)
        self.assertEqual(
            self.client.get(
                ROOT + "/specifications/" + packet["record_id"], headers=BOB
            ).status_code,
            404,
        )
        self.post("/reviews", self.approve, 404, BOB)
