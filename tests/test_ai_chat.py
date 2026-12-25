import os
import unittest
from multiprocessing import get_context
from unittest.mock import Mock, patch
from uuid import uuid4

from langchain_core.messages import AIMessage

from app import app
from services.ai_agent.storage import chat
from services.ai_agent.storage.database import connect
from tests.test_ai_agent import AUTH, BASE, OPTIONS

ALICE = {"Authorization": "Bearer alice-key"}
BOB = {"Authorization": "Bearer bob-key"}
USERS = '{"alice":"alice-key","bob":"bob-key"}'
USAGE = {"input_tokens": 7, "output_tokens": 3, "total_tokens": 10}


def worker(sid, message):
    with patch.dict(
        app.config,
        AI_AGENT_USER_TOKENS=USERS,
        AI_AGENT_TOOL_PERMISSIONS="",
        AI_AGENT_TOKEN="test-access",
        BMF_OPTIONS=OPTIONS,
        BMF_CLIENT_FACTORY=Mock(),
    ) as config:
        invoke = config["BMF_CLIENT_FACTORY"].return_value.bind_tools.return_value.invoke
        invoke.return_value = AIMessage(content="Saved", usage_metadata=USAGE)
        response = app.test_client().post(
            BASE + "/chat", headers=ALICE, json={"session_id": sid, "message": message}
        )
        assert response.status_code == 200, response.json
        return [m.content for m in invoke.call_args.args[0][1:]]


class ChatTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.factory = Mock()
        self.invoke = self.factory.return_value.bind_tools.return_value.invoke
        self.invoke.return_value = AIMessage(content="Saved", usage_metadata=USAGE)
        self.enterContext(
            patch.dict(
                app.config,
                AI_AGENT_TOKEN="test-access",
                AI_AGENT_USER_TOKENS=USERS,
                AI_AGENT_TOOL_PERMISSIONS="",
                BMF_OPTIONS=OPTIONS,
                BMF_CLIENT_FACTORY=self.factory,
            )
        )

    def test_validation(self):
        for path, body in [
            ("/sessions", {"owner_id": "alice"}),
            ("/sessions", {"title": " "}),
            ("/sessions", {"title": "a" * 121}),
            ("/chat", {"session_id": "bad", "message": "ok"}),
            ("/chat", {"session_id": str(uuid4()), "message": "x" * 8001}),
        ]:
            self.assertEqual(
                self.client.post(BASE + path, json=body, headers=ALICE).status_code, 400
            )
        for query in ["limit=101", "cursor=bad", "owner_id=a", "limit=1&limit=2"]:
            self.assertEqual(
                self.client.get(BASE + "/sessions?" + query, headers=ALICE).status_code, 400
            )

    def test_identity_and_storage_fail_closed(self):
        path = BASE + "/sessions"
        self.assertEqual(self.client.get(path).status_code, 401)
        self.assertEqual(self.client.get(path, headers=AUTH).status_code, 403)
        app.config["AI_DATABASE"] = {}
        self.assertEqual(self.client.get(path, headers=ALICE).status_code, 503)
        for invalid in ['{"a":"test-access"}', '{"a":"x","b":"x"}', "bad"]:
            app.config["AI_AGENT_USER_TOKENS"] = invalid
            self.assertEqual(self.client.get(path, headers=ALICE).status_code, 503)

    def test_history_budget(self):
        db = Mock()
        db.execute.return_value.fetchall.return_value = [
            {"question": "new", "answer": "reply"},
            {"question": "old", "answer": "a" * 16000},
        ]
        self.assertEqual(chat.history(db, 1, 2), [("human", "new"), ("ai", "reply")])


@unittest.skipUnless(os.getenv("RUN_CHAT_POSTGRES") == "1", "use scripts/check-ai-chat.sh")
class PostgresTests(unittest.TestCase):
    setUp = ChatTests.setUp

    def create(self):
        r = self.client.post(BASE + "/sessions", json={}, headers=ALICE)
        self.assertEqual(r.status_code, 201, r.json)
        return r.json["session_id"]

    def send(self, sid, msg, headers=ALICE):
        return self.client.post(
            BASE + "/chat", json={"session_id": sid, "message": msg}, headers=headers
        )

    def test_restart_and_ownership(self):
        sid = self.create()
        path = BASE + "/sessions/" + sid
        ctx = get_context("spawn")
        with ctx.Pool(1) as first:
            first.apply(worker, (sid, "Project is Orion"))
            with ctx.Pool(1) as second:
                self.assertEqual(
                    second.apply(worker, (sid, "Name?")), ["Project is Orion", "Saved", "Name?"]
                )
        with ctx.Pool(1) as restarted:
            self.assertEqual(
                restarted.apply(worker, (sid, "Again?")),
                ["Project is Orion", "Saved", "Name?", "Saved", "Again?"],
            )
        self.assertEqual(self.client.get(BASE + "/sessions", headers=BOB).json["items"], [])
        self.assertEqual(self.client.get(path, headers=BOB).status_code, 404)
        self.assertEqual(self.send(sid, "write", BOB).status_code, 404)
        self.assertEqual(self.client.delete(path, headers=BOB).status_code, 404)
        page = self.client.get(path + "?limit=1", headers=ALICE).json
        self.assertEqual(page["items"][0]["content"], "Project is Orion")
        rest = self.client.get(
            path, query_string={"cursor": page["next_cursor"]}, headers=ALICE
        ).json
        self.assertEqual(len(rest["items"]), 5)
        self.assertEqual(rest["items"][0]["usage"], USAGE)
        self.assertEqual(self.client.delete(path, headers=ALICE).status_code, 204)
        self.assertEqual(self.client.get(path, headers=ALICE).status_code, 404)
        with connect(app.config["AI_DATABASE"]) as db:
            self.assertIsNone(
                db.execute("SELECT 1 FROM ai_messages WHERE session_id=%s", (sid,)).fetchone()
            )

    def test_replay_lock_and_context(self):
        sid = self.create()
        other = self.create()
        key = {**ALICE, "Idempotency-Key": str(uuid4())}
        self.invoke.side_effect = TimeoutError
        self.assertEqual(self.send(sid, "hello", key).status_code, 504)
        self.invoke.side_effect = None
        r = self.send(sid, "hello", key)
        self.assertEqual(r.status_code, 200, r.json)
        self.assertEqual(self.send(sid, "hello", key).json, r.json)
        self.assertEqual(self.send(other, "hello", key).status_code, 409)
        self.assertEqual(self.send(sid, "changed", key).status_code, 409)
        self.assertEqual(self.invoke.call_count, 2)
        with connect(app.config["AI_DATABASE"]) as db:
            chat.lock(db, sid)
            self.assertEqual(self.send(sid, "busy").status_code, 409)
            self.assertEqual(
                self.client.delete(BASE + "/sessions/" + sid, headers=ALICE).status_code, 409
            )
        for i in range(7):
            self.assertEqual(self.send(sid, str(i)).status_code, 200)
        self.assertEqual(len(self.invoke.call_args.args[0]), 14)
        self.assertEqual(self.invoke.call_args.args[0][1].content, "0")
        self.assertEqual(
            len(self.client.get(BASE + "/sessions/" + sid, headers=ALICE).json["items"]), 16
        )
        page = self.client.get(BASE + "/sessions?limit=1", headers=ALICE).json
        self.assertEqual(page["items"][0]["session_id"], sid)
        rest = self.client.get(
            BASE + "/sessions", headers=ALICE, query_string={"cursor": page["next_cursor"]}
        ).json
        self.assertEqual(rest["items"][0]["session_id"], other)

    def test_tool_persistence_and_replay(self):
        sid = self.create()
        key = {**ALICE, "Idempotency-Key": str(uuid4())}
        app.config["AI_AGENT_TOOL_PERMISSIONS"] = (
            '{"alice":["health","readiness","liveness","get_item"]}'
        )
        calls = [
            {"name": name, "id": f"remote-{i}", "args": args}
            for i, (name, args) in enumerate(
                [
                    ("health", {}),
                    ("liveness", {}),
                    ("readiness", {}),
                    ("get_item", {"item_id": 999999}),
                    ("list_items", {}),
                    ("private-name", {"token": "private-argument"}),
                ]
            )
        ]
        self.invoke.side_effect = [
            AIMessage(content="", tool_calls=calls, usage_metadata=USAGE),
            AIMessage(content="All probes healthy.", usage_metadata=USAGE),
        ]
        result = self.send(sid, "Check probes and items", key)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json["usage"]["total_tokens"], 20)
        events = self.client.get(
            BASE + "/workflows/" + result.json["workflow_id"] + "/history", headers=ALICE
        ).json["items"]
        tool = next(event for event in events if event["role"] == "tool")
        self.assertEqual(tool["usage"], result.json["usage"])
        summaries = result.json["tools_used"]
        self.assertEqual(
            [s["status"] for s in summaries], ["ok", "ok", "ok", "not_found", "denied", "denied"]
        )
        self.assertEqual(len(result.json["issues"]), 3)
        self.assertEqual(self.send(sid, "Check probes and items", key).json, result.json)
        self.assertEqual(self.invoke.call_count, 2)
        history = self.client.get(BASE + "/sessions/" + sid, headers=ALICE)
        self.assertEqual(history.json["items"][-1]["tools_used"], summaries)
        for hidden in ["private-name", "private-argument", "remote-", "diagnostics"]:
            self.assertNotIn(hidden, history.text)
