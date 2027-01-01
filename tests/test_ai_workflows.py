import os
import unittest
from multiprocessing import get_context
from unittest.mock import patch
from uuid import uuid4

import psycopg

from app import app
from services.ai_agent.storage.database import connect
from services.ai_agent.workflows import review
from tests import test_ai_chat
from tests.test_ai_agent import BASE
from tests.test_ai_chat import ALICE, BOB, USERS

WF = BASE + "/workflows"


def resume(path, body, headers):
    with patch.dict(
        app.config,
        AI_AGENT_USER_TOKENS=USERS,
        AI_AGENT_APPROVERS="alice",
        AI_AGENT_TOKEN="test-access",
    ):
        response = app.test_client().post(path, headers=headers, json=body)
        return response.status_code, response.json


@unittest.skipUnless(os.getenv("RUN_CHAT_POSTGRES") == "1", "use scripts/check-ai-chat.sh")
class Workflows(unittest.TestCase):
    def setUp(self):
        test_ai_chat.ChatTests.setUp(self)
        app.config["AI_AGENT_APPROVERS"] = "alice,bob"
        self.sid = self.client.post(BASE + "/sessions", headers=ALICE, json={}).json["session_id"]
        self.session = BASE + "/sessions/" + self.sid
        self.headers = {**ALICE, "Idempotency-Key": str(uuid4())}
        self.request = {
            "session_id": self.sid,
            "message": "Rename this session",
            "action": {"operation": "rename_session", "arguments": {"title": "Reviewed"}},
        }

    def pause(self):
        reply = self.client.post(BASE + "/chat", headers=self.headers, json=self.request)
        self.assertEqual(reply.status_code, 202, reply.text)
        self.assertEqual(reply.json["status"], "awaiting_approval")
        self.assertEqual(reply.json["pending_action"]["arguments"], {"title": "Reviewed"})
        self.wid = reply.json["workflow_id"]
        self.path = WF + "/" + self.wid
        self.body = {"action_id": reply.json["pending_action"]["action_id"], "comment": "checked"}
        self.assertEqual(
            self.client.post(BASE + "/chat", headers=self.headers, json=self.request).json,
            reply.json,
        )
        self.assertEqual(self.client.get(self.session, headers=ALICE).json["title"], "New chat")
        self.factory.assert_not_called()

    def test_restart_approval(self):
        self.pause()
        listing = self.client.get(WF + "?status=awaiting_approval", headers=ALICE)
        self.assertIn(self.wid, [w["workflow_id"] for w in listing.json["items"]])
        self.assertEqual(
            self.client.post(BASE + "/chat", headers=ALICE, json=self.request).status_code, 409
        )
        path = self.path + "/approve"
        with get_context("spawn").Pool(1) as worker:
            code, result = worker.apply(resume, (path, self.body, self.headers))
        self.assertEqual(code, 200, result)
        self.assertEqual(result["workflow_id"], self.wid)
        self.assertEqual(self.client.post(path, headers=self.headers, json=self.body).json, result)
        self.assertEqual(self.client.get(self.path, headers=ALICE).json["result"], result)
        self.assertEqual(self.client.post(path, headers=ALICE, json=self.body).status_code, 409)
        self.assertEqual(
            self.client.post(
                path, headers=self.headers, json={**self.body, "comment": "changed"}
            ).status_code,
            409,
        )
        self.assertEqual(self.client.get(self.session, headers=ALICE).json["title"], "Reviewed")
        events = self.client.get(self.path + "/history", headers=ALICE).json["items"]
        self.assertEqual([e["step"] for e in events].count("execute"), 1)
        execution = next(e["agent_io"] for e in events if e["step"] == "execute")
        self.assertTrue(execution["input"]["approved"])
        self.assertTrue(execution["output"]["executed"])
        self.assertNotIn("Reviewed", str(events))
        self.assertEqual(self.client.delete(self.session, headers=ALICE).status_code, 204)
        self.assertEqual(self.client.get(self.path, headers=ALICE).status_code, 404)
        with connect(app.config["AI_DATABASE"]) as db:
            for table in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
                self.assertIsNone(
                    db.execute(f"SELECT 1 FROM {table} WHERE thread_id=%s", (self.wid,)).fetchone()
                )

    def test_reject_and_authorization(self):
        self.pause()
        for suffix in ("", "/history"):
            self.assertEqual(self.client.get(self.path + suffix, headers=BOB).status_code, 404)
        for choice in ("/approve", "/reject"):
            path = self.path + choice
            self.assertEqual(self.client.post(path, headers=BOB, json=self.body).status_code, 404)
            with patch.dict(app.config, AI_AGENT_APPROVERS=""):
                self.assertEqual(
                    self.client.post(path, headers=ALICE, json=self.body).status_code, 403
                )
            self.assertEqual(
                self.client.post(path, headers=ALICE, json={"action_id": str(uuid4())}).status_code,
                409,
            )
            self.assertEqual(
                self.client.post(
                    path, headers=ALICE, json={**self.body, "arguments": {}}
                ).status_code,
                400,
            )
        rejected = self.client.post(self.path + "/reject", headers=self.headers, json=self.body)
        self.assertEqual(rejected.json["status"], "rejected")
        self.assertEqual(
            self.client.post(self.path + "/reject", headers=self.headers, json=self.body).json,
            rejected.json,
        )
        self.assertEqual(
            self.client.post(self.path + "/approve", headers=ALICE, json=self.body).status_code, 409
        )
        self.assertEqual(self.client.get(self.session, headers=ALICE).json["title"], "New chat")

    def test_crash_after_commit(self):
        self.pause()
        execute = review.execute

        def crash(*args):
            execute(*args)
            raise psycopg.OperationalError("interrupted")

        with patch.object(review, "execute", side_effect=crash):
            response = self.client.post(
                self.path + "/approve", headers=self.headers, json=self.body
            )
            self.assertEqual(response.status_code, 503, response.text)
        with connect(app.config["AI_DATABASE"]) as db:
            first = review.action(db, self.wid)["executed_at"]
        self.assertIsNotNone(first)
        with patch.dict(app.config, AI_AGENT_APPROVERS=""):
            self.assertEqual(self.client.post(self.path + "/retry", headers=ALICE).status_code, 403)
        resumed = self.client.post(self.path + "/retry", headers=ALICE)
        self.assertEqual(resumed.status_code, 200, resumed.text)
        with connect(app.config["AI_DATABASE"]) as db:
            self.assertEqual(review.action(db, self.wid)["executed_at"], first)
        self.assertEqual(len(self.client.get(self.session, headers=ALICE).json["items"]), 2)

    def test_pending_delete(self):
        self.pause()
        page = self.client.get(self.path + "/history?limit=1", headers=ALICE).json
        self.assertEqual(page["items"][0]["step"], "plan_turn")
        rest = self.client.get(
            self.path + "/history", headers=ALICE, query_string={"cursor": page["next_cursor"]}
        ).json
        self.assertEqual(rest["items"][0]["outcome"], "pending")
        self.assertEqual(self.client.delete(self.session, headers=ALICE).status_code, 204)
        self.assertEqual(
            self.client.post(self.path + "/approve", headers=ALICE, json=self.body).status_code, 404
        )

    def test_bounded_retry(self):
        self.invoke.side_effect = TimeoutError
        body = {"session_id": self.sid, "message": "hello"}
        for _ in range(3):
            r = self.client.post(BASE + "/chat", headers=self.headers, json=body)
            self.assertEqual(r.status_code, 504, r.text)
        self.assertEqual(
            self.client.post(BASE + "/chat", headers=self.headers, json=body).status_code, 409
        )
        self.assertFalse(r.json["error"]["retryable"])
        detail = self.client.get(WF + "/" + r.json["error"]["workflow_id"], headers=ALICE)
        self.assertEqual(detail.json["status"], "failed")
        events = self.client.get(
            WF + "/" + r.json["error"]["workflow_id"] + "/history", headers=ALICE
        ).json["items"]
        failures = [e["agent_io"]["output"]["error"] for e in events if e["step"] == "tools"]
        self.assertEqual(failures, ["InferenceFailure"] * 3)
        self.assertEqual(self.invoke.call_count, 3)
        self.invoke.side_effect = None
        self.assertEqual(
            self.client.post(BASE + "/chat", headers=ALICE, json=body).status_code, 200
        )
