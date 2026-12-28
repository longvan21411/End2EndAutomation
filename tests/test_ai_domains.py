import json
import os
import unittest
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from langchain_core.messages import AIMessage

from app import app
from services.ai_agent.agents import domains, registry
from services.ai_agent.run_scheduled import run_due
from services.ai_agent.storage import agent_versions, chat
from services.ai_agent.storage.database import connect
from tests import test_ai_chat
from tests.test_ai_agent import BASE
from tests.test_ai_chat import ALICE, BOB, USAGE

CASES = {
    "excel": "Excel XLOOKUP example",
    "git": "Explain a Git rebase",
    "cicd": "Review my CI/CD pipeline",
    "dotnet": "Explain .NET restore",
    "react_express": "Review React/Express middleware",
    "csharp": "Explain C# async",
    "cpp": "Explain C++20 RAII",
}


class Routing(unittest.TestCase):
    def test_permissions(self):
        self.assertEqual(set(CASES), set(domains.SPECIALISTS))
        for role, prompt in CASES.items():
            with self.subTest(role=role):
                self.assertEqual(domains.select(prompt, registry.GENERAL), role)
                self.assertIsNone(domains.select(prompt, registry.CFW))
                with self.assertRaises(PermissionError):
                    domains.answer(role, registry.CFW, None, None, None, None)
        self.assertEqual(domains.select("GitLab CI pipeline", registry.GENERAL), "cicd")
        self.assertEqual(domains.select("C# and .NET", registry.GENERAL), "csharp")
        self.assertIsNone(domains.select("digital signature", registry.GENERAL))


@unittest.skipUnless(os.getenv("RUN_CHAT_POSTGRES") == "1", "use check-ai-chat.sh")
class Integration(unittest.TestCase):
    def setUp(self):
        test_ai_chat.ChatTests.setUp(self)
        app.config["AI_SCHEDULED_SUBJECTS"] = "alice"

    def schedule(self, **values):
        sid = self.client.post(BASE + "/sessions", headers=ALICE, json={}).json["session_id"]
        self.addCleanup(self.client.delete, BASE + "/sessions/" + sid, headers=ALICE)
        headers = {**ALICE, "Idempotency-Key": str(uuid4())}
        body = {
            "session_id": sid,
            "message": "Review Excel XLOOKUP",
            "use_documents": False,
            "scheduled_for": datetime.now(UTC).isoformat(),
            **values,
        }
        return self.client.post(BASE + "/chat", headers=headers, json=body)

    def test_due(self):
        reply = self.schedule()
        self.assertEqual(reply.status_code, 202, reply.json)
        path = BASE + "/workflows/" + reply.json["workflow_id"]
        self.assertEqual(self.client.post(path + "/retry", headers=ALICE).status_code, 409)
        self.factory.assert_not_called()
        self.factory.return_value.invoke.return_value = AIMessage(
            content="Reviewed", usage_metadata=USAGE
        )
        run_due(app)
        run_due(app)
        detail = self.client.get(path, headers=ALICE).json
        self.assertEqual(detail["status"], "completed", detail)
        self.assertEqual(self.factory.call_args.args[0].max_tokens, 1024)
        self.assertEqual(self.factory.call_args.args[0].max_retries, 0)
        self.factory.return_value.invoke.assert_called_once()

    def test_revocation(self):
        reply = self.schedule()
        app.config["AI_SCHEDULED_SUBJECTS"] = ""
        run_due(app)
        path = BASE + "/workflows/" + reply.json["workflow_id"]
        self.assertEqual(self.client.get(path, headers=ALICE).json["step"], "revoked")
        self.assertEqual(self.schedule().status_code, 403)
        self.factory.assert_not_called()

    def test_pending_and_cancellation(self):
        reply = self.schedule(scheduled_for=(datetime.now(UTC) + timedelta(hours=1)).isoformat())
        path = BASE + "/workflows/" + reply.json["workflow_id"]
        run_due(app)
        self.assertEqual(self.client.get(path, headers=ALICE).json["step"], "scheduled")
        self.assertEqual(self.client.delete(path + "/schedule", headers=BOB).status_code, 404)
        self.assertEqual(self.client.delete(path + "/schedule", headers=ALICE).status_code, 204)
        self.assertEqual(self.client.get(path, headers=ALICE).json["step"], "cancelled")
        self.assertEqual(self.schedule(message="Check health now").status_code, 403)
        action = {"operation": "rename_session", "arguments": {"title": "Blocked"}}
        self.assertEqual(self.schedule(action=action).status_code, 403)
        self.factory.assert_not_called()

    def test_all_domains(self):
        session = self.client.post(BASE + "/sessions", headers=ALICE, json={}).json
        sid = session["session_id"]
        self.addCleanup(self.client.delete, BASE + "/sessions/" + sid, headers=ALICE)
        client = self.factory.return_value
        client.invoke.return_value = AIMessage(content="Reviewed", usage_metadata=USAGE)
        for role, prompt in CASES.items():
            with self.subTest(role=role):
                headers = {**ALICE, "Idempotency-Key": str(uuid4())}
                body = {"session_id": sid, "message": prompt, "use_documents": False}
                reply = self.client.post(BASE + "/chat", headers=headers, json=body)
                self.assertEqual(reply.status_code, 200, reply.json)
                self.assertEqual(
                    reply.json, self.client.post(BASE + "/chat", headers=headers, json=body).json
                )
                system = client.invoke.call_args.args[0][0].content
                self.assertIn(domains.SPECIALISTS[role].instructions().strip(), system)
                detail = self.client.get(
                    BASE + "/tokens/workflows/" + reply.json["workflow_id"], headers=ALICE
                ).json
                self.assertEqual(
                    [e["role"] for e in detail["events"]], ["planner", role, "reviewer", "response"]
                )
                usage = [r for r in detail["rows"] if r["usage_source"] == "provider"]
                self.assertEqual(
                    [(r["agent_role"], r["total_tokens"]) for r in usage], [(role, 10)]
                )
                self.assertNotIn(prompt, str(detail["events"]))
                report = self.client.post(
                    BASE + "/tokens/report", headers=ALICE, json={"role": role, "session": sid}
                )
                self.assertEqual(report.json["totals"][0]["total"], 10)
        self.assertEqual(client.invoke.call_count, len(CASES))
        client.bind_tools.assert_not_called()

    def test_project_evidence_required(self):
        profile = registry.CFW.model_dump(mode="json")
        profile["skills"]["git"] = ["git_review"]
        profile["subjects"] = ["alice"]
        app.config["AI_USER_AGENTS"] = json.dumps([profile])
        path = BASE + "/sessions"
        self.assertEqual(
            self.client.post(path, headers=BOB, json={"agent_id": "cfw"}).status_code, 403
        )
        sid = self.client.post(path, headers=ALICE, json={"agent_id": "cfw"}).json["session_id"]
        self.addCleanup(self.client.delete, path + "/" + sid, headers=ALICE)
        reply = self.client.post(
            BASE + "/chat", headers=ALICE, json={"session_id": sid, "message": "Explain Git"}
        )
        self.assertIn("sufficient evidence", reply.json["answer"])
        self.factory.assert_not_called()

    def test_old_general_binding(self):
        with connect(app.config["AI_DATABASE"]) as db:
            owner = chat.principal(db, "alice")
            sid = str(
                agent_versions.create_session(db, owner, "Legacy", registry.ORIGINAL_GENERAL)[
                    "session_id"
                ]
            )
        self.addCleanup(self.client.delete, BASE + "/sessions/" + sid, headers=ALICE)
        reply = self.client.post(
            BASE + "/chat",
            headers=ALICE,
            json={"session_id": sid, "message": "Explain Git", "use_documents": False},
        )
        self.assertEqual(reply.status_code, 200, reply.json)
        self.factory.return_value.bind_tools.assert_called_once()
