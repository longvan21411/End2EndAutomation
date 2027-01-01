"""Authorized reporting and ledger reconciliation."""

import json
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from langchain_core.messages import AIMessage

from app import app
from services.ai_agent.agents import requirement_report as report
from services.ai_agent.storage.database import connect
from tests.test_ai_chat import ALICE, BASE, BOB, USAGE
from tests.test_requirement_specifications import Specification


class Usage(unittest.TestCase):
    def test_availability(self):
        row = {"agent_role": "requirement", "calls": 0, "missing": 0, "total": 0}
        self.assertEqual(report.usage([])["state"], "no_data")
        self.assertEqual(report.usage([row])["known_tokens"], 0)
        partial = report.usage(
            [
                dict(row, calls=1, total=8),
                dict(row, calls=1, total=None, missing=1),
                dict(row, agent_role="git", total=42),
            ]
        )
        self.assertEqual(
            (partial["calls"], partial["known_tokens"], partial["state"]), (2, 8, "partial")
        )
        self.assertIsNone(partial["cost"])


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "disposable PostgreSQL")
class Integration(Specification, unittest.TestCase):
    skills = (*Specification.skills, *report.SKILLS)

    def test_ledger(self):
        profiles = json.loads(app.config["AI_USER_AGENTS"])
        profiles[0]["skills"]["tool"] = ["chat"]
        app.config["AI_USER_AGENTS"] = json.dumps(profiles)
        sessions = BASE + "/sessions"
        sid = self.client.post(sessions, headers=ALICE, json={"agent_id": "cfw"}).json["session_id"]
        self.addCleanup(self.client.delete, sessions + "/" + sid, headers=ALICE)
        self.factory.return_value.invoke.return_value = AIMessage(
            content="Review", usage_metadata=USAGE
        )
        headers = {**ALICE, "Idempotency-Key": str(uuid4())}
        body = {
            "session_id": sid,
            "message": "Review this requirement: server shall respond quickly.",
            "use_documents": False,
        }
        for _ in range(2):
            reply = self.client.post(BASE + "/chat", headers=headers, json=body)
            self.assertEqual(reply.status_code, 200, reply.json)
        wid = reply.json["workflow_id"]
        with connect(app.config["AI_DATABASE"]) as db:
            db.execute(
                """INSERT INTO ai_agent_token_usage(owner_id,workflow_id,step,provider,
              total_tokens,status,agent_role,usage_source,attempt)
              SELECT owner_id,workflow_id,'requirement','BMF',NULL,'error',
              'requirement','provider',2 FROM ai_workflows WHERE workflow_id=%s""",
                (wid,),
            )
        r = self.post("/report", {})
        self.assertEqual(r["usage"]["known_tokens"], USAGE["total_tokens"])
        self.assertEqual((r["usage"]["calls"], r["usage"]["state"]), (2, "partial"))
        self.assertEqual(r["activity"][0]["workflow_id"], wid)
        self.assertNotIn("quickly", str(r))

    def test_baselines(self):
        self.start()
        q = {"profile_revision": 1}
        for pin in self.members:
            self.post("/drafts/" + pin["requirement_id"] + "/quality", q)
        for n in (2, 1):
            packet = self.post("/specifications", {**self.body, "members": self.members[:n]})
            ref = dict(q, packet=packet["record_id"], digest=packet["digest"])
            review = self.post("/reviews", {**self.approve, **ref}, 200, BOB)
            body = dict(ref, approval=review["record_id"], name=f"release-{n}")
            frozen = self.post("/baselines", body, key=f"freeze-{n}")
            self.assertEqual(frozen, self.post("/baselines", body, key=f"freeze-{n}"))
        r = self.post("/report", q)
        self.assertEqual((r["drafts"], r["coverage"], r["member_delta"]), (2, 1, -1))
        self.assertEqual(r["drafts"], len(self.post("/workspace", dict(q, kind="drafts"))["items"]))
        self.assertNotIn("200 ms", str(r))
        self.assertEqual(self.post("/report", q, 200, BOB)["quality_state"], "no_data")
        self.post("/report", {}, 409)
        with patch.object(report, "compute", side_effect=TimeoutError):
            self.post("/report", q, 504)
        with patch("services.ai_agent.routes.monotonic", side_effect=[0, 11]):
            self.post("/report", q, 504)
        compute = report.compute

        def revoke(*args):
            result = compute(*args)
            self.configure(grant=False)
            return result

        self.addCleanup(self.configure)
        with patch.object(report, "compute", revoke):
            self.post("/report", q, 403)
        self.post("/report", q, 403)
