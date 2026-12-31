import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from app import app
from services.ai_agent.agents import project_requirements as req
from services.ai_agent.agents import registry
from tests.test_ai_chat import ALICE, BASE, BOB
from tests.test_cfw_policy import Fixture
from tests.test_requirement_conflicts import ROOT
from tests.test_requirement_specifications import Specification


class Validation(unittest.TestCase):
    def test_rejected_or_mismatched_review(self):
        packet = {
            "record_id": "one",
            "actor": "author",
            "reviewer": "bob",
            "profile_revision": 1,
            "members": [],
            "digest": "abc",
        }
        review = {**packet, "actor": "other", "packet": "one", "outcome": "reject"}
        self.assertEqual(req.approval(packet, review, None), "rejected")
        for change in [{"members": [{}]}, {"actor": "author"}, {"digest": "xyz"}]:
            with self.assertRaises(req.chat.Conflict):
                req.approval(packet, {**review, **change}, None)

    def test_mapping(self):
        self.assertEqual(req.approval({}, None, None), "draft")
        self.assertEqual(req.classification.classify("It shall respond.")["levels"], ["unknown"])
        self.assertEqual(
            set(req.classification.classify("The system software shall respond.")["levels"]),
            {"system", "software"},
        )
        rid = str(uuid4())
        with self.assertRaises(ValueError):
            req.Evidence(
                configuration_version="a" * 64,
                profile_revision=1,
                baseline_id=str(uuid4()),
                members=[{"requirement_id": rid, "revision": n} for n in (1, 2)],
            )


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use disposable RAG harness")
class Projection(Specification, unittest.TestCase):
    call = Fixture.call
    reviewed = Fixture.reviewed
    activate = Fixture.activate

    def test_frozen_review(self):
        packet = self.start()
        self.base = BASE + "/agents/cfw/expert/"
        app.config["AI_AGENT_APPROVERS"] = "bob"
        self.version = registry.configured(app.config["AI_USER_AGENTS"])[
            "cfw"
        ].configuration_version
        self.activate(["requirements.read"])
        path = "requirements/evidence"
        shared = {"profile_revision": 1, "packet_id": packet["record_id"]}
        self.assertEqual(self.call(path, shared, BOB)["decision"], "draft")
        review = self.post("/reviews", self.approve, 200, BOB)
        frozen = self.post(
            "/baselines", {**self.ref, "approval": review["record_id"], "name": "Edition"}
        )
        body = {"profile_revision": 1, "baseline_id": frozen["record_id"], "members": self.members}
        result = self.call(path, body)
        self.assertEqual(result["review_id"], review["record_id"])
        self.assertEqual(result["outcome"], review["outcome"])
        self.assertEqual(result["decision"], "approved")
        self.call(path, body, BOB, status=404)
        self.call(path, {**body, "profile_revision": 2}, status=409)
        self.call(
            path, {**body, "members": [{"requirement_id": str(uuid4()), "revision": 1}]}, status=404
        )
        self.edit()
        self.call(path, {**body, "members": [{**self.members[0], "revision": 2}]}, status=409)
        owner = self.call(path, body)
        self.assertIn("300 ms", str(owner))
        reviewer = self.call(path, shared, BOB)
        self.assertIn("200 ms", str(reviewer))
        self.assertNotIn("300 ms", str(reviewer))
        self.assertNotIn("source_id", str(reviewer))
        self.assertTrue(any(m["stale"] for m in reviewer["items"]))
        self.assertEqual(
            self.client.get(ROOT + "/baselines/" + frozen["record_id"], headers=ALICE).json, frozen
        )
        fleat = registry.configured(app.config["AI_USER_AGENTS"])["fleat"]
        with (
            patch.object(self, "base", BASE + "/agents/fleat/expert/"),
            patch.object(self, "version", fleat.configuration_version),
        ):
            self.call(path, shared, status=403)
        self.activate([], 1)
        self.call(path, body, status=403)
        self.activate(["requirements.read"], 2)
        self.assertEqual(self.call(path, body), owner)
        session = self.client.post(BASE + "/sessions", headers=BOB, json={"agent_id": "cfw"})
        self.addCleanup(
            self.client.delete, BASE + "/sessions/" + session.json["session_id"], headers=BOB
        )
        reply = self.client.post(
            BASE + "/chat",
            headers=BOB,
            json={
                "session_id": session.json["session_id"],
                "message": "What response time is required?",
            },
        )
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertNotIn("300 ms", reply.text)
        self.assertNotIn("200 ms", reply.text)
        project = req.projection

        def revoke(*args):
            response = project(*args)
            self.assertEqual(self.client.delete(ROOT + self.source, headers=ALICE).status_code, 204)
            return response

        with patch.object(req, "projection", revoke):
            self.call(path, shared, BOB, status=404)
        self.call(path, body, status=404)
        self.factory.assert_not_called()
