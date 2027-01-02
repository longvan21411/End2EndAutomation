import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import uuid4

from flask import g, has_request_context
from flask.testing import FlaskClient
from langchain_core.messages import AIMessage

from app import app
from services.ai_agent.limits import RateLimit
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


class IndependentClient(FlaskClient):
    """Simulated concurrent requests need separate Flask globals and teardown."""

    def open(self, *args, **kwargs):
        if has_request_context():
            with self.application.app_context():
                return super().open(*args, **kwargs)
        return super().open(*args, **kwargs)


class ChatTests(unittest.TestCase):
    def setUp(self):
        # Each case uses the same subjects. Keep the production limit with a fresh time window.
        self.enterContext(
            patch.dict(app.extensions, ai_limit=RateLimit(app.extensions["ai_limit"].limit))
        )
        self.enterContext(patch.object(app, "test_client_class", IndependentClient))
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
        db.execute.return_value.fetchone.return_value = None  # No revoked managed citation
        db.execute.return_value.fetchall.return_value = [
            {"question": "new", "answer": "reply"},
            {"question": "old", "answer": "a" * 16000},
        ]
        self.assertEqual(chat.history(db, 1, 2), [("human", "new"), ("ai", "reply")])


@unittest.skipUnless(os.getenv("RUN_CHAT_POSTGRES") == "1", "use scripts/check-ai-chat.sh")
class PostgresTests(unittest.TestCase):
    setUp = ChatTests.setUp

    def test_nested_request_preserves_outer_connection(self):
        with app.test_request_context(BASE + "/sessions", headers=ALICE):
            outer = g.trace_db = Mock()
            g.ai_subject = "alice"
            response = app.test_client().get(BASE + "/sessions", headers=BOB)
            self.assertEqual(response.status_code, 200)
            self.assertIs(g.trace_db, outer)
            self.assertEqual(g.ai_subject, "alice")
            outer.close.assert_not_called()
        outer.close.assert_called_once_with()

    def create(self):
        r = self.client.post(BASE + "/sessions", json={}, headers=ALICE)
        self.assertEqual(r.status_code, 201, r.json)
        return r.json["session_id"]

    def send(self, sid, msg, headers=ALICE):
        return self.client.post(
            BASE + "/chat", json={"session_id": sid, "message": msg}, headers=headers
        )

    def test_agent_boundaries(self):
        from services.ai_agent.agents.registry import CFW, CORE

        catalog = self.client.get(BASE + "/agents", headers=ALICE).json
        self.assertEqual(len(catalog["system"]), 16)
        self.assertEqual(
            [(a["id"], a["name"]) for a in catalog["user"]],
            [("general", "General Assistant"), ("cfw", "CFW Agent"), ("fleat", "FLeaT Agent")],
        )

        def create(agent, headers=ALICE):
            return self.client.post(BASE + "/sessions", headers=headers, json={"agent_id": agent})

        for agent in catalog["system"]:
            self.assertEqual(create(agent["id"]).status_code, 403)
        sid = create("cfw").json["session_id"]
        for extra in [
            {"source": "chat_memory"},
            {"use_documents": False},
            {"action": {"operation": "rename_session", "arguments": {"title": "x"}}},
        ]:
            response = self.client.post(
                BASE + "/chat", headers=ALICE, json={"session_id": sid, "message": "hi", **extra}
            )
            self.assertEqual(response.status_code, 403, response.json)
        self.assertEqual(
            self.client.get(BASE + "/sessions/" + sid, headers=ALICE).json["items"], []
        )
        result = self.send(sid, "Check health now")
        self.assertEqual(result.status_code, 200, result.json)
        self.assertIn("sufficient evidence", result.json["answer"])
        self.factory.assert_not_called()
        custom = {
            **CFW.model_dump(mode="json"),
            "subjects": ["alice"],
            "skills": {**CORE, "tool": ["chat", "calculator"]},
        }
        app.config["AI_USER_AGENTS"] = json.dumps([custom])
        self.assertEqual(create("cfw", BOB).status_code, 403)
        self.assertEqual(self.send(sid, "hi").status_code, 403)
        self.assertEqual(self.send(self.create(), "private general topic").status_code, 200)
        other = create("cfw").json["session_id"]
        self.assertEqual(self.send(other, "hello").status_code, 200)
        messages = self.invoke.call_args.args[0]
        self.assertIn(CFW.instructions, messages[0].content)
        self.assertEqual([m.content for m in messages[1:]], ["hello"])
        specs = self.factory.return_value.bind_tools.call_args.args[0]
        self.assertEqual([s["function"]["name"] for s in specs], ["calculator"])
        self.assertEqual(self.send(other, "continue").status_code, 200)
        self.assertEqual(
            [m.content for m in self.invoke.call_args.args[0][1:]], ["hello", "Saved", "continue"]
        )

    def test_agent_playground(self):
        from services.ai_agent.agents.registry import CORE

        app.config["AI_AGENT_ADMINS"] = "alice"
        path = BASE + "/agents/playground"
        agent = {
            "id": "trial",
            "name": "Trial",
            "subjects": ["alice"],
            "skills": {**CORE, "tool": ["chat"]},
            "instructions": "Use trial instructions.",
        }
        draft = {"profile": agent, "enabled": False, "revision": 0}
        body = {"agent_id": "trial", "prompt": "hello", "draft": draft, "creating": True}
        headers = {**ALICE, "Idempotency-Key": str(uuid4())}

        def run(data=body, auth=headers):
            return self.client.post(path, headers=auth, json=data)

        self.assertEqual(run(auth=BOB).status_code, 403)
        self.assertEqual(run(auth=ALICE).status_code, 400)
        self.assertEqual(run({**body, "action": {}}).status_code, 400)
        self.assertEqual(run({**body, "creating": False}).status_code, 409)
        agent["subjects"] = ["bob"]
        self.assertEqual(run().status_code, 403)
        agent["subjects"] = ["alice"]
        agent["documents"] = [str(uuid4())]
        self.assertEqual(run().status_code, 403)
        agent["documents"] = []
        invoke = self.factory.return_value.invoke
        invoke.return_value = AIMessage(content="Trial reply", usage_metadata=USAGE)
        response = run()
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json
        sid = result["session_id"]
        wid = result["workflow_id"]
        self.addCleanup(self.client.delete, BASE + "/sessions/" + sid, headers=ALICE)
        self.assertEqual(result["status"], "completed")
        self.assertGreaterEqual(result["elapsed_ms"], 0)
        self.assertEqual(result["usage"], [{"provider": "BMF", "total": 10, "missing": 0}])
        self.assertIn(agent["instructions"], invoke.call_args.args[0][0].content)
        self.assertEqual(run().status_code, 409)
        invoke.assert_called_once()
        self.assertNotIn("trial", self.client.get(BASE + "/agents/management", headers=ALICE).text)
        self.assertNotIn(sid, self.client.get(BASE + "/sessions", headers=ALICE).text)
        self.assertEqual(self.send(sid, "continue").status_code, 403)
        detail = BASE + "/workflows/" + wid
        self.assertEqual(self.client.get(detail, headers=BOB).status_code, 404)
        self.assertEqual(
            self.client.get(detail, headers=ALICE).json["result"]["answer"], "Trial reply"
        )
        self.assertTrue(
            self.client.get(BASE + "/tokens/workflows/" + wid, headers=ALICE).json["playground"]
        )
        self.assertEqual(
            self.client.post(BASE + "/agents", headers=ALICE, json=draft).status_code, 201
        )
        self.assertEqual(run().status_code, 409)
        draft["revision"] = 1
        agent["subjects"] = ["bob"]
        self.assertEqual(
            self.client.put(BASE + "/agents/trial", headers=ALICE, json=draft).status_code, 200
        )
        draft["revision"] = 2
        agent["subjects"] = ["alice"]
        self.assertEqual(run({**body, "creating": False}).status_code, 403)

    def test_manage_agents(self):
        from services.ai_agent.agents.registry import CORE

        app.config["AI_AGENT_ADMINS"] = "alice"
        path = BASE + "/agents"
        profile = {
            "id": "team_" + uuid4().hex,
            "name": "Test assistant",
            "instructions": "Help.",
            "subjects": ["alice"],
            "skills": {**CORE, "tool": ["chat"]},
        }
        data = {"profile": profile, "enabled": True, "revision": 0}
        target = path + "/" + profile["id"]

        def directory(user=ALICE):
            result = self.client.get(path + "/management", headers=user)
            self.assertEqual(result.status_code, 200, result.text)
            return result.json

        invalid = {**profile, "skills": {**profile["skills"], "website_crawl": ["import"]}}
        self.assertEqual(
            self.client.post(path, headers=ALICE, json={**data, "profile": invalid}).status_code,
            400,
        )
        self.assertFalse(directory(BOB)["can_manage"])
        roles = {role["id"]: role for role in directory()["system"]}
        self.assertEqual(
            {k: r["required_skills"] for k, r in roles.items() if r["required_skills"]}, CORE
        )
        self.assertEqual(roles["website_crawl"]["project_skills"], [])
        self.assertEqual(roles["research"]["project_skills"], ["knowledge", "repository"])
        self.assertEqual(
            roles["requirement"]["project_skills"],
            [
                "acceptance_criteria_generate",
                "ambiguity_detection",
                "change_impact_analysis",
                "change_request_generate",
                "completeness_analysis",
                "conflict_detection",
                "consistency_check",
                "coverage_analysis",
                "dependency_analysis",
                "duplicate_detection",
                "gap_analysis",
                "implementation_compliance",
                "requirement_clarification",
                "requirement_classify",
                "requirement_compare",
                "requirement_extract",
                "requirement_generate",
                "requirement_linking",
                "requirement_normalize",
                "requirement_report",
                "requirement_review",
                "requirement_search",
                "requirement_summary",
                "srs_generate",
                "test_case_generate",
                "test_coverage_analysis",
                "test_scenario_generate",
                "testability_analysis",
                "traceability_analysis",
                "user_story_generate",
            ],
        )
        self.assertEqual(
            roles["react_express"]["project_skills"],
            [
                "api_contract_review",
                "architecture_review",
                "browser_debug",
                "code_review",
                "database_query_review",
                "dependency_analysis",
                "express_middleware_review",
                "express_route_analysis",
                "node_async_analysis",
                "node_memory_analysis",
                "node_runtime_analysis",
                "patch_generation",
                "patch_verification",
                "react_component_analysis",
                "react_error_handling",
                "react_hooks_review",
                "react_performance",
                "react_render_debug",
                "react_state_analysis",
                "react_ui_review",
                "test_execution",
                "test_generation",
                "typescript_analysis",
                "web_review",
            ],
        )
        for limits in ({"max_attempts": 0}, {"max_attempts": 4}, {"model_timeout_seconds": 121}):
            bad = {**data, "profile": {**profile, **limits}}
            self.assertEqual(self.client.post(path, headers=ALICE, json=bad).status_code, 400)
        for skills in [
            {**profile["skills"], "react_express": ["unknown"]},
            {**profile["skills"], "react_express": ["patch_verification", "unknown_patch"]},
            {**profile["skills"], "react_express": []},
            {**profile["skills"], "git": []},
            {**profile["skills"], "git": ["chat"]},
            {**profile["skills"], "research": ["chat_memory"]},
            {k: v for k, v in profile["skills"].items() if k != "reviewer"},
        ]:
            bad = {**data, "profile": {**profile, "skills": skills}}
            self.assertEqual(self.client.post(path, headers=ALICE, json=bad).status_code, 400)
        self.assertEqual(self.client.post(path, headers=BOB, json=data).status_code, 403)
        self.assertEqual(
            self.client.put(
                path + "/general",
                headers=ALICE,
                json={**data, "profile": {**profile, "id": "general"}},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                path,
                headers=ALICE,
                json={**data, "profile": {**profile, "documents": [str(uuid4())]}},
            ).status_code,
            403,
        )
        self.assertEqual(self.client.post(path, headers=ALICE, json=data).status_code, 201)
        self.assertEqual(self.client.post(path, headers=ALICE, json=data).status_code, 409)
        self.assertNotIn(profile["id"], str(directory(BOB)))
        session = self.client.post(
            BASE + "/sessions", headers=ALICE, json={"agent_id": profile["id"]}
        )
        self.factory.return_value.invoke.return_value = AIMessage(
            content="ok", usage_metadata=USAGE
        )
        sid = session.json["session_id"]
        reply = self.send(sid, "hello")
        self.assertEqual(reply.status_code, 200, reply.json)
        result = directory()
        agent = next(a for a in result["user"] if a["id"] == profile["id"])
        self.assertEqual(agent["session_count"], 1)
        self.assertEqual(agent["activity"]["tokens"], 10)
        self.assertEqual(agent["activity"]["runs"], 1)
        self.assertEqual(agent["activity"]["history"][0]["workflow_id"], reply.json["workflow_id"])
        self.assertNotIn(reply.json["workflow_id"], str(directory(BOB)))

        def monitor(section, user=ALICE, key=profile["id"]):
            return self.client.get(f"{path}/{key}/monitor/{section}", headers=user)

        for section in ("sessions", "workflows", "tokens"):
            self.assertEqual(monitor(section, BOB).status_code, 403)
            self.assertEqual(monitor(section, key="planner").status_code, 403)
        self.assertEqual([r["session_id"] for r in monitor("sessions").json["items"]], [sid])
        self.assertEqual(
            [r["workflow_id"] for r in monitor("workflows").json["items"]],
            [reply.json["workflow_id"]],
        )
        usage = monitor("tokens").json["items"]
        self.assertEqual(sum(r["total"] or 0 for r in usage), 10)
        self.assertNotIn(sid, monitor("sessions", key="general").text)
        self.assertNotIn(reply.json["workflow_id"], monitor("workflows", key="general").text)
        # Same account, separate assistant. Its calls must not change this total.
        other = self.create()
        self.addCleanup(self.client.delete, BASE + "/sessions/" + other, headers=ALICE)
        self.assertEqual(self.send(other, "hello").status_code, 200)
        self.assertEqual(sum(r["total"] or 0 for r in monitor("tokens").json["items"]), 10)
        second = self.client.post(
            BASE + "/sessions", headers=ALICE, json={"agent_id": profile["id"]}
        ).json["session_id"]
        self.addCleanup(self.client.delete, BASE + "/sessions/" + second, headers=ALICE)
        page = monitor("sessions?limit=1").json
        self.assertEqual(page["items"][0]["session_id"], second)
        page = monitor("sessions?limit=1&cursor=" + page["next_cursor"]).json
        self.assertEqual([r["session_id"] for r in page["items"]], [sid])
        self.assertIsNone(page["next_cursor"])
        data.update(revision=agent["revision"])
        profile["subjects"].append("bob")
        self.assertEqual(self.client.put(target, headers=ALICE, json=data).status_code, 200)
        for section in ("sessions", "workflows", "tokens"):
            self.assertEqual(monitor(section, BOB).json["items"], [])
        agent = next(a for a in directory()["user"] if a["id"] == profile["id"])
        data["revision"] = 0
        self.assertEqual(self.client.put(target, headers=BOB, json=data).status_code, 403)
        self.assertEqual(self.client.put(target, headers=ALICE, json=data).status_code, 409)
        data.update(enabled=False, revision=agent["revision"])
        self.assertEqual(self.client.put(target, headers=ALICE, json=data).status_code, 200)
        self.assertEqual(self.send(sid, "hello").status_code, 403)
        self.assertEqual(monitor("tokens").status_code, 403)
        self.assertNotIn(profile["id"], str(self.client.get(path, headers=ALICE).json))
        self.client.delete(BASE + "/sessions/" + sid, headers=ALICE)

    def test_git_profile_access(self):
        from services.ai_agent.agents.registry import CORE

        app.config["AI_AGENT_ADMINS"] = "alice"
        app.config["AI_AGENT_TOOL_PERMISSIONS"] = '{"alice":[]}'
        path = BASE + "/agents"
        key = "git_test_" + uuid4().hex
        profile = {
            "id": key,
            "name": "Git test",
            "instructions": "Review Git",
            "skills": {**CORE, "tool": ["chat", "calculate"], "git": ["git_review"]},
        }
        data = {"profile": profile, "enabled": True, "revision": 0}
        self.assertEqual(self.client.post(path, headers=ALICE, json=data).status_code, 201)

        def grants():
            catalog = self.client.get(path + "/management", headers=ALICE).json
            return next(a for a in catalog["user"] if a["id"] == key)["effective_skills"]

        self.assertEqual(grants()["tool"], ["chat"])
        self.assertEqual(grants()["git"], ["git_review"])
        sid = self.client.post(BASE + "/sessions", headers=ALICE, json={"agent_id": key}).json[
            "session_id"
        ]
        self.addCleanup(self.client.delete, BASE + "/sessions/" + sid, headers=ALICE)
        invoke = self.factory.return_value.invoke
        invoke.return_value = AIMessage(content="Reviewed", usage_metadata=USAGE)
        self.assertEqual(self.send(sid, "Explain Git").status_code, 200)
        self.assertIn("Git specialist", invoke.call_args.args[0][0].content)
        del profile["skills"]["git"]
        data["revision"] = 1
        self.assertEqual(self.client.put(path + "/" + key, headers=BOB, json=data).status_code, 403)
        self.assertEqual(
            self.client.put(path + "/" + key, headers=ALICE, json=data).status_code, 200
        )
        self.assertNotIn("git", grants())
        self.assertEqual(self.send(sid, "Explain Git").status_code, 403)
        invoke.assert_called_once()

    def test_managed_revisions(self):
        from services.ai_agent.agents.registry import CORE

        app.config["AI_AGENT_ADMINS"] = "alice"
        key = "audit_" + uuid4().hex
        base = BASE + "/agents"
        path = base + "/" + key
        profile = {
            "id": key,
            "name": "Audit",
            "subjects": ["alice"],
            "instructions": "Original instructions",
            "skills": {**CORE, "tool": ["chat"], "react_express": ["web_review"]},
        }
        data = {"profile": profile, "enabled": True, "revision": 0}
        self.assertEqual(self.client.post(base, headers=ALICE, json=data).status_code, 201)
        session = self.client.post(BASE + "/sessions", headers=ALICE, json={"agent_id": key}).json
        sid = session["session_id"]
        self.addCleanup(self.client.delete, BASE + "/sessions/" + sid, headers=ALICE)
        self.factory.return_value.invoke.return_value = AIMessage(
            content="Retained", usage_metadata=USAGE
        )

        def effective():
            directory = self.client.get(base + "/management", headers=ALICE).json
            return next(a for a in directory["user"] if a["id"] == key)["effective_skills"]

        self.assertEqual(effective()["react_express"], ["web_review"])
        self.assertEqual(self.send(sid, "Review Node.js async code").status_code, 200)
        self.assertIn(
            "React/Node.js specialist",
            self.factory.return_value.invoke.call_args.args[0][0].content,
        )
        data.update(enabled=False, revision=1)
        self.assertEqual(self.client.put(path, headers=ALICE, json=data).status_code, 200)
        self.assertEqual(effective(), {})
        self.assertEqual(self.send(sid, "Review Node.js").status_code, 403)
        self.factory.return_value.invoke.assert_called_once()
        del profile["skills"]["react_express"]
        profile.update(instructions="New policy", subjects=["bob"])
        data["revision"] = 2
        self.assertEqual(self.client.put(path, headers=ALICE, json=data).status_code, 200)
        # Exercise an upgrade with several snapshots but only one current pointer.
        migration = Path("services/ai_agent/storage/migrations/017_agent_revisions.sql")
        with connect(app.config["AI_DATABASE"]) as db, db.transaction(force_rollback=True):
            db.execute("CREATE SCHEMA upgrade_test")
            db.execute("SET LOCAL search_path=upgrade_test,public")
            db.execute(migration.read_text())
            baseline = db.execute(
                """SELECT r.operation,r.revision,r.enabled,r.changed_by=a.updated_by AS actor,
                    r.changed_at=a.updated_at AS stamp
                FROM upgrade_test.ai_agent_revisions r JOIN ai_user_agents a USING(agent_id)
                WHERE r.agent_id=%s""",
                (key,),
            ).fetchall()
            self.assertEqual(
                baseline,
                [
                    {
                        "operation": "baseline",
                        "revision": 3,
                        "enabled": False,
                        "actor": True,
                        "stamp": True,
                    }
                ],
            )
        versions = path + "/versions"
        restore = path + "/restore"
        request = {"revision": 3, "target": 1}
        for route in (versions, versions + "/1"):
            self.assertEqual(self.client.get(route, headers=BOB).status_code, 403)
        self.assertEqual(self.client.post(restore, headers=BOB, json=request).status_code, 403)
        self.assertEqual(
            self.client.get(base + "/general/versions", headers=ALICE).status_code, 403
        )
        first = self.client.get(versions + "?limit=2", headers=ALICE).json
        self.assertEqual([r["revision"] for r in first["items"]], [3, 2])
        last = self.client.get(versions + "?cursor=" + first["next_cursor"], headers=ALICE).json
        self.assertEqual(last["items"][0]["operation"], "create")
        self.assertEqual(last["items"][0]["version"], first["items"][1]["version"])
        self.assertFalse(first["items"][1]["enabled"])
        self.assertEqual(self.client.get(versions + "/0", headers=ALICE).status_code, 404)
        for invalid in ({"target": 0}, {"target": 3}, {"enabled": False}):
            self.assertEqual(
                self.client.post(restore, headers=ALICE, json={**request, **invalid}).status_code,
                400,
            )
        result = self.client.post(restore, headers=ALICE, json=request)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json["revision"], 4)
        self.assertEqual(self.client.post(restore, headers=ALICE, json=request).status_code, 409)
        history = self.client.get(versions, headers=ALICE).json["items"]
        self.assertEqual(len(history), 4)
        self.assertEqual(effective()["react_express"], ["web_review"])
        self.assertEqual(history[0]["restored_from"], 1)
        self.assertEqual(history[0]["editor"], "alice")
        self.assertTrue(history[0]["changed_at"])
        self.assertEqual(history[0]["version"], session["configuration_version"])
        snapshot = self.client.get(versions + "/4", headers=ALICE).json
        self.assertEqual(snapshot["profile"]["instructions"], "Original instructions")
        self.assertEqual(snapshot["profile"]["subjects"], ["alice"])
        self.assertTrue(snapshot["enabled"])
        self.assertNotIn(key, self.client.get(base, headers=BOB).text)
        self.assertEqual(
            self.client.get(BASE + "/sessions/" + sid, headers=ALICE).json["items"][-1]["content"],
            "Retained",
        )
        self.assertEqual(
            self.client.post(restore, headers=ALICE, json={"revision": 4, "target": 2}).status_code,
            200,
        )
        self.assertNotIn(key, self.client.get(base, headers=ALICE).text)
        app.config["AI_USER_AGENTS"] = json.dumps([profile])
        self.assertEqual(self.client.get(versions, headers=ALICE).status_code, 403)
        self.assertEqual(
            self.client.post(restore, headers=ALICE, json={"revision": 5, "target": 1}).status_code,
            403,
        )

    def test_agent_versions(self):
        from services.ai_agent.agents.registry import CORE

        profile = {
            "id": "custom",
            "name": "Custom",
            "instructions": "Answer briefly.",
            "skills": {**CORE, "tool": ["chat"]},
            "max_attempts": 1,
            "model_timeout_seconds": 0.5,
        }

        def session():
            app.config["AI_USER_AGENTS"] = json.dumps([profile])
            reply = self.client.post(BASE + "/sessions", headers=ALICE, json={"agent_id": "custom"})
            self.assertEqual(reply.status_code, 201, reply.json)
            return reply.json["session_id"]

        original = session()
        catalog = self.client.get(BASE + "/agents", headers=ALICE).json
        version = catalog["user"][-1]["version"]
        approvals = [s["name"] for s in catalog["skills"] if s["requires_approval"]]
        from services.ai_agent.git.write_catalog import WRITES

        self.assertCountEqual(approvals, ["rename_session", *WRITES])
        self.factory.return_value.invoke.side_effect = TimeoutError
        reply = self.send(original, "hello")
        self.assertEqual(reply.status_code, 504, reply.json)
        self.assertFalse(reply.json["error"]["retryable"])
        self.assertEqual(self.factory.call_args.args[0].timeout_seconds, 0.5)
        profile["max_attempts"] = 2
        newer = session()
        self.assertEqual(self.send(original, "hello").status_code, 403)
        with connect(app.config["AI_DATABASE"]) as db:
            rows = db.execute(
                """SELECT session_id,version,configuration FROM ai_sessions s
                JOIN ai_agent_versions v ON s.agent_id=v.agent_id
                AND s.configuration_version=v.version
                WHERE session_id IN (%s,%s)""",
                (original, newer),
            ).fetchall()
        saved = {str(r["session_id"]): r for r in rows}
        self.assertEqual(saved[original]["version"], version)
        self.assertNotEqual(saved[newer]["version"], version)
        self.assertEqual(saved[original]["configuration"]["profile"]["max_attempts"], 1)
        self.assertNotIn("subjects", catalog["user"][-1])

    def test_invalid_agent_output(self):
        sid = self.create()
        with patch(
            "services.ai_agent.agents.system.planner.route", return_value={"plan": "execute"}
        ):
            reply = self.send(sid, "hello")
        self.assertEqual(reply.status_code, 502, reply.json)
        self.assertEqual(reply.json["error"]["code"], "agent_contract")
        wid = reply.json["error"]["workflow_id"]
        retry = self.client.post(BASE + "/workflows/" + wid + "/retry", headers=ALICE)
        self.assertEqual(retry.status_code, 409)
        self.factory.assert_not_called()
        self.assertEqual(self.send(sid, "hello").status_code, 200)

    def test_token_retry(self):
        sid = self.create()
        self.invoke.side_effect = [TimeoutError, AIMessage(content="ok", usage_metadata=USAGE)]
        reply = self.send(sid, "retry me")
        wid = reply.json["error"]["workflow_id"]
        self.assertEqual(
            self.client.post(BASE + "/workflows/" + wid + "/retry", headers=ALICE).status_code, 200
        )
        detail = self.client.get(BASE + "/tokens/workflows/" + wid, headers=ALICE).json
        calls = [r for r in detail["rows"] if r["usage_source"] == "provider"]
        self.assertEqual([(r["attempt"], r["total_tokens"]) for r in calls], [(1, None), (2, 10)])
        self.client.delete(BASE + "/sessions/" + sid, headers=ALICE)

    def test_agent_tokens(self):
        sid = self.create()
        report = BASE + "/tokens/report"

        def query(user=ALICE, **kw):
            response = self.client.post(report, headers=user, json=dict(session=sid, **kw))
            self.assertEqual(response.status_code, 200, response.text[:200])
            return response.json

        self.invoke.side_effect = [
            AIMessage(
                content="",
                tool_calls=[{"id": "first", "name": "calculator", "args": {}}],
                usage_metadata=USAGE,
            ),
            AIMessage(content="Done", usage_metadata=USAGE),
            AIMessage(content="Unknown"),
        ]
        key = {**ALICE, "Idempotency-Key": str(uuid4())}
        saved = self.send(sid, "Usage private", key)
        self.assertEqual(saved.status_code, 200, saved.json)
        self.send(sid, "Usage private", key)
        result = query(provider="BMF")
        self.assertEqual(result["totals"][0]["total"], 20)
        self.assertEqual(result["totals"][0]["calls"], 2)
        self.assertEqual(query(prompts=True)["turns"][0]["bmf"], 20)
        self.assertEqual(query(role="tool")["totals"][0]["total"], 20)
        self.assertEqual(query(role="planner")["totals"][0]["total"], 0)
        self.assertEqual(query(BOB)["rows"], [])
        path = BASE + "/tokens/workflows/" + saved.json["message_id"]
        self.assertEqual(self.client.get(path, headers=BOB).status_code, 404)
        detail = self.client.get(path, headers=ALICE).json
        self.assertEqual(detail["agent_id"], "general")
        self.assertEqual(detail["prompt"], "Usage private")
        self.assertTrue(
            all(r["request_id"] == saved.headers["X-Request-ID"] for r in detail["rows"])
        )
        self.assertNotIn("Usage private", str(query(export=True)))
        self.send(sid, "No usage")
        self.assertIsNone(query(availability="unavailable")["totals"][0]["total"])
        self.assertEqual(query()["totals"][0]["missing"], 1)
        self.client.delete(BASE + "/sessions/" + sid, headers=ALICE)
        self.assertEqual(query()["rows"], [])

    def test_request_traces(self):
        sid = self.create()
        path = BASE + "/traces"
        live = []

        def during_model(*args, **kwargs):
            with ThreadPoolExecutor(1) as pool:
                snapshot = pool.submit(app.test_client().get, path, headers=ALICE).result()
                live.extend(snapshot.json["items"])
            return AIMessage(content="Saved", usage_metadata=USAGE)

        self.invoke.side_effect = during_model
        response = self.send(sid, "Trace my project")
        self.assertEqual(response.status_code, 200, response.json)
        rid = response.headers["X-Request-ID"]
        self.assertTrue(any(r["request_id"] == rid and r["status_code"] is None for r in live))
        query = path + "?selected=" + rid
        result = self.client.get(query, headers=ALICE).json
        self.assertEqual(result["selected"], rid)
        row = next(r for r in result["items"] if r["request_id"] == rid)
        self.assertEqual(row["status_code"], 200)
        self.assertEqual(row["workflow_id"], response.json["workflow_id"])
        self.assertEqual(row["status"], "completed")
        self.assertEqual(row["agent_id"], "general")
        self.assertEqual(row["prompt"], "Trace my project")
        self.assertTrue(row["session_created"] and row["prompt_saved"] and row["reply_saved"])
        self.assertEqual(result["events"][0]["step"], "plan_turn")
        self.assertFalse(any(t["path"].endswith("/traces") for t in result["items"]))
        self.assertNotIn("alice-key", str(result))
        other = self.client.get(query, headers=BOB).json
        self.assertIsNone(other["selected"])
        self.assertNotIn(rid, str(other))
        self.assertNotIn("Trace my project", str(other))
        self.assertEqual(self.client.get(path, headers=AUTH).status_code, 403)
        self.client.delete(BASE + "/sessions/" + sid, headers=ALICE)
        self.assertNotIn(rid, str(self.client.get(query, headers=ALICE).json))

    def test_system_logs(self):
        sid = self.create()
        self.invoke.side_effect = TimeoutError
        with self.assertLogs("observability.access", level="ERROR") as logs:
            response = self.send(sid, "hello")
        self.assertEqual(response.status_code, 504)
        wid = response.json["error"]["workflow_id"]
        path = BASE + "/system-logs/" + wid
        self.assertEqual(self.client.get(path, headers=BOB).status_code, 404)
        self.assertEqual(self.client.get(path, headers=AUTH).status_code, 403)
        result = self.client.get(path, headers=ALICE)
        items = result.json["items"]
        self.assertEqual(items[0]["message"], "Prompt saved")
        self.assertTrue(any(e["level"] == "DEBUG" for e in items))
        self.assertTrue(any(e.get("outcome") == "error" for e in items))
        access = items[-1]
        self.assertEqual(access["level"], "ERROR")
        self.assertEqual(access["message"], logs.records[-1].getMessage())
        self.assertEqual(access["request_id"], response.headers["X-Request-ID"])
        self.assertEqual(access["error_code"], "bmf_timeout")
        self.assertNotIn("hello", result.text)
        self.assertNotIn("alice-key", result.text)
        with connect(app.config["AI_DATABASE"]) as db:
            db.execute("DELETE FROM ai_request_traces WHERE workflow_id=%s", (wid,))
            db.execute(
                "UPDATE ai_workflow_events SET outcome='legacy' "
                "WHERE workflow_id=%s AND step='plan_turn'",
                (wid,),
            )
        again = self.client.get(path, headers=ALICE).json["items"]
        self.assertEqual(again[-1], access)
        self.assertTrue(any(e["level"] == "UNKNOWN" for e in again))
        self.client.delete(BASE + "/sessions/" + sid, headers=ALICE)
        self.assertEqual(self.client.get(path, headers=ALICE).status_code, 404)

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
        self.assertEqual(len(tool["agent_io"]["output"]["calls"]), 6)
        self.assertNotIn("All probes healthy.", str(events))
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
            self.assertNotIn(hidden, str(events))
