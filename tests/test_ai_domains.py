import json
import os
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock, patch
from uuid import uuid4

from langchain_core.messages import AIMessage
from langgraph.checkpoint.postgres import PostgresSaver
from pydantic import ValidationError

from app import app
from services.ai_agent.agents import domains, execution, registry
from services.ai_agent.agents.contracts import AgentInput, AgentOutput, ReadBatch
from services.ai_agent.agents.system import planner
from services.ai_agent.run_scheduled import run_due
from services.ai_agent.schemas import ChatRequest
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
    def test_web_review_precedence(self):
        for message, role in [
            ("React hooks", "react_express"),
            ("JSX attributes", "react_express"),
            ("TSX props", "react_express"),
            ("Express.js middleware", "react_express"),
            ("Review React/Express", "react_express"),
            ("Explain Node.js streams", "react_express"),
            ("NODEJS and Git", "react_express"),
            ("Node JS event loop", "react_express"),
            ("Git for Node.js", "git"),
            ("GitLab CI Node.js build", "cicd"),
            ("React build in GitLab CI", "react_express"),
            ("GitLab CI for React", "cicd"),
            ("Git rebase of TSX changes", "git"),
            ("Express middleware in a CI/CD pipeline", "react_express"),
            ("/git status React", "git"),
        ]:
            with self.subTest(message=message):
                payload = ChatRequest(session_id=uuid4(), message=message, use_documents=False)
                self.assertEqual(
                    planner.route(payload, [], registry.GENERAL),
                    {"plan": "specialist", "specialist": role},
                )

    def test_node_requires_explicit_intent_and_grant(self):
        for message in ("tree node", "node 20", "cluster nodes", "myNode.js", "node.json"):
            self.assertIsNone(domains.select(message, registry.GENERAL))
        for profile in (registry.CFW, registry.ORIGINAL_GENERAL):
            self.assertIsNone(domains.select("Node.js", profile))

    def test_ui_review(self):
        agent = registry.Assistant(
            id="design",
            name="Design",
            instructions="Review designs",
            skills={
                **registry.CORE,
                "tool": ["chat"],
                "react_express": ["web_review"],
                "git": ["git_review"],
                "ui_ux": ["ui_review"],
            },
        )
        for prompt, expected in [
            ("Review my UI", "ui_ux"),
            ("UI/UX critique of React", "ui_ux"),
            ("Implement React UI layout", "react_express"),
            ("React design review", "react_express"),
            ("Git UI/UX changes", "git"),
            ("database design", None),
        ]:
            self.assertEqual(domains.select(prompt, agent), expected)
        for profile, version in zip(
            (registry.GENERAL, registry.CFW, registry.FLEAT),
            (
                "c889c29c463153c4096a2458be7d46fec89fb4204f620e2815f02dde4a5a296a",
                "231957d2c6ff9784614275b76470c019ed9d7211dd1153b29d1dc015b36bd3cf",
                "3be30c05feee833d22e7b705a98c1e722c7c3500c90ab5fdedaa5574b446352d",
            ),
            strict=True,
        ):
            self.assertEqual(profile.configuration_version, version)
            self.assertIsNone(domains.select("Review my UI", profile))
            with self.assertRaises(PermissionError):
                domains.answer("ui_ux", profile, None, None, None, None)
        with self.assertRaises(ValidationError):
            registry.Assistant.model_validate(
                {**agent.model_dump(), "skills": {**agent.skills, "ui_ux": ["ui_unregistered"]}}
            )
        self.assertIn(("ui_ux", "ui_mockup"), registry.SKILLS)
        skill = registry.SKILLS["ui_ux", "ui_review"].describe()
        self.assertEqual(skill["dispatch"], "review")
        self.assertIn("BMF", skill["dependencies"])
        self.assertTrue(skill["source"].endswith("/system/ui_ux.py"))

    def test_requirement_review(self):
        profile = registry.CFW.model_dump()
        profile["skills"].update(
            requirement=["requirement_review"], git=["git_review"], ui_ux=["ui_review"]
        )
        agent = registry.Assistant.model_validate(profile)
        for prompt, expected in [
            ("Review this requirement: Git shall record changes", "requirement"),
            ("Requirements review for UI/UX", "requirement"),
            ("Assess the following functional requirements", "requirement"),
            ("Git requirements review", "git"),
            ("Review my UI requirements", "ui_ux"),
            ("Explain Git requirements", "git"),
            ("Review requirements.txt", None),
            ("What are the system requirements?", None),
        ]:
            self.assertEqual(domains.select(prompt, agent), expected, prompt)
        for default in (registry.GENERAL, registry.ORIGINAL_GENERAL, registry.CFW, registry.FLEAT):
            self.assertIsNone(domains.select("Review these requirements", default))
        profile["skills"]["requirement"] = ["git_review"]
        with self.assertRaises(ValidationError):
            registry.Assistant.model_validate(profile)
        skill = registry.SKILLS["requirement", "requirement_review"].describe()
        self.assertEqual(
            (skill["dispatch"], skill["effect"], skill["version"]), ("review", "read", 1)
        )
        self.assertIn("BMF", skill["dependencies"])

    def test_permissions(self):
        self.assertEqual(set(CASES) | {"ui_ux", "requirement"}, set(domains.SPECIALISTS))
        for role, prompt in CASES.items():
            with self.subTest(role=role):
                self.assertEqual(domains.select(prompt, registry.GENERAL), role)
                self.assertIsNone(domains.select(prompt, registry.CFW))
                with self.assertRaises(PermissionError):
                    domains.answer(role, registry.CFW, None, None, None, None)
        self.assertEqual(domains.select("GitLab CI pipeline", registry.GENERAL), "cicd")
        self.assertEqual(domains.select("C# and .NET", registry.GENERAL), "csharp")
        self.assertIsNone(domains.select("digital signature", registry.GENERAL))


class SkillDispatch(unittest.TestCase):
    def setUp(self):
        self.session = uuid4()
        self.payload = ChatRequest(
            session_id=self.session, message="Explain Git", use_documents=False
        )
        self.invoke = Mock(return_value={"answer": "Reviewed", "model": "test", "usage": USAGE})
        self.lookup = Mock(return_value=[])

    def dispatch(
        self,
        role="git",
        name="git_review",
        agent=registry.GENERAL,
        attempt=1,
        searches=3,
        payload=None,
    ):
        task = AgentInput(
            step=role,
            attempt=attempt,
            state={
                "owner_id": "alice",
                "session_id": str(self.session),
                "sequence": 1,
                "plan": "specialist",
                "specialist": role,
                "searches_left": searches,
            },
        )
        return execution.dispatch(
            task,
            name,
            agent,
            payload or self.payload,
            [],
            self.lookup,
            self.invoke,
            workflow_id="workflow",
            request_id="request",
        )

    def test_requirement_revoked_before_dispatch(self):
        profile = registry.CFW.model_dump()
        profile["skills"]["requirement"] = ["requirement_review"]
        payload = self.payload.model_copy(
            update={"message": "Review these requirements", "use_documents": True}
        )
        plan = planner.route(payload, [], registry.Assistant.model_validate(profile))
        self.assertEqual(plan, {"plan": "specialist", "specialist": "requirement"})
        del profile["skills"]["requirement"]
        for denied in (registry.Assistant.model_validate(profile), registry.FLEAT):
            with self.assertRaises(PermissionError):
                self.dispatch(plan["specialist"], "requirement_review", denied, payload=payload)
        self.lookup.assert_not_called()
        self.invoke.assert_not_called()

    def test_shared_review_contract(self):
        for role, skill in [("react_express", "web_review"), ("cicd", "pipeline_review")]:
            with self.subTest(role=role):
                self.invoke.reset_mock()
                payload = self.payload.model_copy(update={"message": CASES[role]})
                result = self.dispatch(role, skill, payload=payload)
                self.assertEqual(result.status, "success")
                context = result.invocation
                self.assertEqual((context.role, context.skill), (role, skill))
                self.assertEqual(
                    context.configuration_version, registry.GENERAL.configuration_version
                )
                self.assertEqual(result.data.answer, "Reviewed")
                self.invoke.assert_called_once()
                self.assertEqual(self.invoke.call_args.kwargs["allowed"], set())
                self.lookup.assert_not_called()
                with self.assertRaises(ValidationError):
                    AgentOutput(
                        step=role, updates={"evidence": [], "searches_left": 3, "approved": True}
                    )

    def test_web_review_denials_and_exhaustion(self):
        role, skill = "react_express", "web_review"
        payload = self.payload.model_copy(update={"message": CASES[role]})
        for profile in (registry.CFW, registry.ORIGINAL_GENERAL):
            with self.subTest(profile=profile.name):
                self.assertNotIn("specialist", planner.route(payload, [], profile))
                with self.assertRaises(PermissionError):
                    self.dispatch(role, skill, agent=profile, payload=payload)
        with patch.object(execution, "monotonic", side_effect=[0, 121, 121]):
            self.assertEqual(self.dispatch(role, skill, payload=payload).status, "timed_out")
        required = payload.model_copy(update={"use_documents": True})
        self.assertEqual(
            self.dispatch(role, skill, payload=required, searches=0).status, "timed_out"
        )
        self.lookup.assert_not_called()
        result = self.dispatch(role, skill, payload=required)
        self.assertEqual(result.status, "success")
        self.assertIn("sufficient evidence", result.data.answer)
        self.assertIsNone(result.data.usage)
        self.assertGreater(self.lookup.call_count, 0)
        self.invoke.assert_not_called()

    def test_web_skill_catalog_and_dispatch_boundary(self):
        role = "react_express"
        catalog = registry.catalog({})
        system = next(s for s in catalog["system"] if s["id"] == role)
        self.assertEqual(system["name"], "React/Node.js")
        self.assertEqual(
            system["skills"],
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
        for item in catalog["skills"]:
            if item["role"] == role and item["name"] != "web_review":
                self.assertEqual(
                    item["dispatch"],
                    "job"
                    if item["name"] in ("browser_debug", "test_execution", "patch_verification")
                    else "analysis",
                )
                self.assertFalse(registry.GENERAL.can(role, item["name"]))
                with self.assertRaises(PermissionError):
                    self.dispatch(role, item["name"])
        (review,) = [
            s for s in catalog["skills"] if s["role"] == role and s["name"] == "web_review"
        ]
        self.assertEqual((review["dispatch"], review["schema_version"]), ("review", 1))
        self.assertEqual((review["effect"], review["available"]), ("read", True))
        self.assertEqual((review["max_attempts"], review["max_searches"]), (3, 3))
        for key in ("arguments", "result"):
            self.assertIn(review[key], catalog["skill_schemas"])
        self.assertEqual(system["unavailable_skills"], [])
        with self.assertRaises(PermissionError):
            self.dispatch(role, "unknown_skill")
        self.invoke.assert_not_called()
        self.lookup.assert_not_called()

    def test_catalog_and_pinned_grants(self):
        for profile, version in [
            (
                registry.ORIGINAL_GENERAL,
                "f3115c46776a0a138454cb192718c801a68664c3146715d4d79f0f19a6462b4c",
            ),
            (registry.GENERAL, "c889c29c463153c4096a2458be7d46fec89fb4204f620e2815f02dde4a5a296a"),
            (registry.CFW, "231957d2c6ff9784614275b76470c019ed9d7211dd1153b29d1dc015b36bd3cf"),
        ]:
            self.assertEqual(profile.configuration_version, version)
        catalog = registry.catalog({})
        skills = catalog["skills"]
        git = [s for s in skills if s["role"] == "git"]
        self.assertEqual({s["name"] for s in git}, registry.SYSTEM["git"].SKILLS)
        git = [s for s in git if s["name"] == "git_review"]
        self.assertEqual(git[0]["effect"], "read")
        self.assertEqual(git[0]["max_searches"], 3)
        for key in ("arguments", "result"):
            self.assertFalse(catalog["skill_schemas"][git[0][key]]["additionalProperties"])
        from services.ai_agent.git.write_catalog import WRITES

        self.assertEqual(
            {s["name"] for s in skills if s["effect"] == "write"},
            {
                "ambiguity_detection",
                "implementation_compliance",
                "test_scenario_generate",
                "test_case_generate",
                "test_coverage_analysis",
                "requirement_compare",
                "change_impact_analysis",
                "change_request_generate",
                "requirement_linking",
                "traceability_analysis",
                "coverage_analysis",
                "user_story_generate",
                "acceptance_criteria_generate",
                "requirement_generate",
                "srs_generate",
                "requirement_clarification",
                "consistency_check",
                "conflict_detection",
                "dependency_analysis",
                "gap_analysis",
                "completeness_analysis",
                "duplicate_detection",
                "rename_session",
                "requirement_classify",
                "requirement_extract",
                "requirement_normalize",
                "testability_analysis",
                *WRITES,
            },
        )
        self.assertNotIn("handler", json.dumps(skills))

    def test_denials_before_execution(self):
        for changes in [
            {"name": "git_push"},
            {"name": "formula_review"},
            {"role": "excel"},
            {"agent": registry.CFW},
            {"agent": registry.ORIGINAL_GENERAL},
            {"payload": self.payload.model_copy(update={"session_id": uuid4()})},
            {"agent": registry.GENERAL.model_copy(update={"max_attempts": 1}), "attempt": 2},
        ]:
            with self.subTest(changes=changes), self.assertRaises(PermissionError):
                self.dispatch(**changes)
        self.invoke.assert_not_called()
        self.lookup.assert_not_called()

    def test_invalid_draft_and_patch(self):
        self.invoke.return_value["tools_used"] = [{"name": "rename_session"}]
        with self.assertRaises(ValidationError):
            self.dispatch()
        with self.assertRaises(ValidationError):
            AgentOutput(step="git", updates={"evidence": [], "searches_left": 3, "approved": True})

    def test_timeout_and_limits(self):
        profile = registry.GENERAL.model_copy(update={"model_timeout_seconds": 2.0})
        self.invoke.return_value = ({"error": {"code": "bmf_timeout", "retryable": True}}, 504)
        result = self.dispatch(agent=profile)
        self.assertEqual(result.status, "timed_out")
        self.assertEqual(result.provider_error, self.invoke.return_value)
        self.assertLessEqual(self.invoke.call_args.kwargs["timeout_cap"], 2)
        self.assertEqual(self.invoke.call_args.kwargs["allowed"], set())
        self.invoke.assert_called_once()
        payload = self.payload.model_copy(update={"use_documents": True})
        self.assertEqual(self.dispatch(payload=payload, searches=0).status, "timed_out")
        self.lookup.assert_not_called()
        with patch.object(execution, "monotonic", side_effect=[0, 3, 3]):
            self.assertEqual(self.dispatch(agent=profile).status, "timed_out")
        self.invoke.assert_called_once()

    def test_partial_reads_in_plan_order(self):
        ok = self.dispatch()
        self.invoke.side_effect = TimeoutError
        timeout = self.dispatch("excel", "formula_review")
        batch = ReadBatch.aggregate(2, {1: timeout, 0: ok})
        self.assertEqual(batch.status, "partial")
        self.assertEqual(batch.results[0].data.answer, "Reviewed")
        self.assertEqual(batch.results[1].invocation.role, "excel")
        self.assertEqual(batch.results[1].error_code, "agent_timeout")
        for count, results in [(2, {1: ok}), (4, dict.fromkeys(range(4), ok))]:
            with self.assertRaises(ValueError):
                ReadBatch.aggregate(count, results)
        other = self.dispatch(agent=registry.GENERAL.model_copy(update={"max_attempts": 1}))
        with self.assertRaises(ValidationError):
            ReadBatch.aggregate(2, {0: ok, 1: other})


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

    def test_git_resume_after_timeout(self):
        def stats():
            return self.client.post(
                BASE + "/git/monitor",
                headers=ALICE,
                json={"view": "overview", "project": "general"},
            ).json

        before = stats()
        url = BASE + "/sessions"
        sid = self.client.post(url, headers=ALICE, json={}).json["session_id"]
        self.addCleanup(self.client.delete, url + "/" + sid, headers=ALICE)
        headers = {**ALICE, "Idempotency-Key": str(uuid4())}
        body = {"session_id": sid, "message": "Explain Git rebase", "use_documents": False}
        invoke = self.factory.return_value.invoke
        invoke.side_effect = [TimeoutError(), AIMessage(content="Reviewed", usage_metadata=USAGE)]
        failed = self.client.post(BASE + "/chat", headers=headers, json=body)
        self.assertEqual(failed.status_code, 504, failed.text)
        self.assertEqual(failed.json["error"]["code"], "bmf_timeout")
        wid = failed.json["error"]["workflow_id"]
        reply = self.client.post(BASE + "/chat", headers=headers, json=body)
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(reply.json["workflow_id"], wid)
        self.assertEqual(invoke.call_count, 2)
        detail = self.client.get(BASE + "/tokens/workflows/" + wid, headers=ALICE).json
        self.assertEqual(
            [e["role"] for e in detail["events"] if e["role"] == "git"], ["git", "git"]
        )
        self.assertEqual(sum(r["total_tokens"] or 0 for r in detail["rows"]), 10)

        attempts = [e["agent_io"]["output"] for e in detail["events"] if e["role"] == "git"]
        self.assertEqual(
            [(a["attempt"], a["result"]) for a in attempts], [(1, "timeout"), (2, "ok")]
        )
        current = stats()
        self.assertEqual(current["executions"] - before["executions"], 1)
        self.assertEqual(current["attempts"] - (before["attempts"] or 0), 2)
        self.assertEqual(current["tokens"] - (before["tokens"] or 0), 10)

    def test_web_retry_monitor(self):
        url = BASE + "/sessions"
        sid = self.client.post(url, headers=ALICE, json={}).json["session_id"]
        self.addCleanup(self.client.delete, url + "/" + sid, headers=ALICE)
        headers = {**ALICE, "Idempotency-Key": str(uuid4())}
        body = {"session_id": sid, "message": CASES["react_express"], "use_documents": False}
        invoke = self.factory.return_value.invoke
        invoke.side_effect = [TimeoutError(), AIMessage(content="Reviewed", usage_metadata=USAGE)]
        failed = self.client.post(BASE + "/chat", headers=headers, json=body)
        self.assertEqual(failed.status_code, 504, failed.text)
        self.assertEqual(failed.json["error"]["code"], "bmf_timeout")
        wid = failed.json["error"]["workflow_id"]
        reply = self.client.post(BASE + "/chat", headers=headers, json=body)
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(reply.json["workflow_id"], wid)
        self.assertEqual(invoke.call_count, 2)
        response = self.client.post(
            BASE + "/react-node/monitor", headers=ALICE, json={"view": "trace", "workflow_id": wid}
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            [(r["attempt"], r["result"]) for r in response.json["items"]],
            [("2", "ok"), ("1", "timeout")],
        )
        self.assertNotIn(body["message"], response.text)

    def test_requirement_profile_revocation(self):
        app.config["AI_AGENT_ADMINS"] = "alice"
        path = BASE + "/agents"
        key = "review_" + uuid4().hex
        profile = {
            "id": key,
            "name": "Review",
            "instructions": "Review supplied text",
            "subjects": ["alice"],
            "skills": {**registry.CORE, "tool": ["chat"], "requirement": ["requirement_review"]},
        }
        data = {"profile": profile, "enabled": True, "revision": 0}
        self.assertEqual(self.client.post(path, headers=ALICE, json=data).status_code, 201)
        session = self.client.post(BASE + "/sessions", headers=ALICE, json={"agent_id": key})
        sid = session.json["session_id"]
        self.addCleanup(self.client.delete, BASE + "/sessions/" + sid, headers=ALICE)
        body = {
            "session_id": sid,
            "message": "Review this requirement: Git shall respond quickly.",
            "use_documents": False,
        }
        client = self.factory.return_value
        client.invoke.return_value = AIMessage(
            content="Specify a time limit.", usage_metadata=USAGE
        )
        reply = self.client.post(BASE + "/chat", headers=ALICE, json=body)
        self.assertEqual(reply.status_code, 200, reply.json)
        self.assertIn("Requirement specialist", client.invoke.call_args.args[0][0].content)
        del profile["skills"]["requirement"]
        data["revision"] = 1
        self.assertEqual(
            self.client.put(path + "/" + key, headers=ALICE, json=data).status_code, 200
        )
        with patch.object(execution, "dispatch") as dispatch:
            self.assertEqual(
                self.client.post(BASE + "/chat", headers=ALICE, json=body).status_code, 403
            )
            dispatch.assert_not_called()
        client.invoke.assert_called_once()
        client.bind_tools.assert_not_called()

    def test_ui_review_replay(self):
        profile = {
            "id": "design",
            "name": "Design",
            "instructions": "Review designs",
            "subjects": ["alice"],
            "skills": {**registry.CORE, "tool": ["chat"], "ui_ux": ["ui_review"]},
        }
        url = BASE + "/sessions"

        def create():
            return self.client.post(url, headers=ALICE, json={"agent_id": "design"})

        app.config["AI_USER_AGENTS"] = json.dumps([{**profile, "subjects": []}])
        self.assertEqual(create().status_code, 403)
        app.config["AI_USER_AGENTS"] = json.dumps([profile])
        sid = create().json["session_id"]
        self.addCleanup(self.client.delete, url + "/" + sid, headers=ALICE)
        client = self.factory.return_value
        client.invoke.return_value = AIMessage(content="Improve focus", usage_metadata=USAGE)
        body = {
            "session_id": sid,
            "message": "UI/UX critique of navigation",
            "use_documents": False,
        }
        headers = {**ALICE, "Idempotency-Key": str(uuid4())}
        with patch.object(execution, "dispatch", wraps=execution.dispatch) as dispatch:
            reply = self.client.post(BASE + "/chat", headers=headers, json=body)
            self.assertEqual(reply.status_code, 200, reply.json)
            self.assertEqual(
                self.client.post(BASE + "/chat", headers=headers, json=body).json, reply.json
            )
            dispatch.assert_called_once()
        wid = reply.json["workflow_id"]
        self.assertEqual(str(dispatch.call_args.kwargs["workflow_id"]), wid)
        self.assertIn("No browser", reply.json["answer"])
        client.invoke.assert_called_once()
        client.bind_tools.assert_not_called()
        detail = self.client.get(BASE + "/tokens/workflows/" + wid, headers=ALICE).json
        self.assertEqual(
            [
                (r["agent_role"], r["total_tokens"])
                for r in detail["rows"]
                if r["usage_source"] == "provider"
            ],
            [("ui_ux", 10)],
        )
        with connect(app.config["AI_DATABASE"]) as db:
            checkpoint = PostgresSaver(db).get({"configurable": {"thread_id": wid}})
            self.assertEqual(checkpoint["channel_values"]["specialist"], "ui_ux")

    def test_pinned_web_review_replay(self):
        url = BASE + "/sessions"
        session = self.client.post(url, headers=ALICE, json={}).json
        sid = session["session_id"]
        self.addCleanup(self.client.delete, url + "/" + sid, headers=ALICE)
        self.assertEqual(session["configuration_version"], registry.GENERAL.configuration_version)
        client = self.factory.return_value
        client.invoke.return_value = AIMessage(content="Reviewed", usage_metadata=USAGE)
        prompt = CASES["react_express"]
        body = {"session_id": sid, "message": prompt, "use_documents": False}
        headers = {**ALICE, "Idempotency-Key": str(uuid4())}
        with patch.object(execution, "dispatch", wraps=execution.dispatch) as dispatch:
            reply = self.client.post(BASE + "/chat", headers=headers, json=body)
            self.assertEqual(reply.status_code, 200, reply.json)
            replay = self.client.post(BASE + "/chat", headers=headers, json=body)
            self.assertEqual(replay.json, reply.json)
            dispatch.assert_called_once()
            task, skill, profile = dispatch.call_args.args[:3]
            self.assertEqual((task.role, skill), ("react_express", "web_review"))
            self.assertEqual(profile.configuration_version, session["configuration_version"])
        client.invoke.assert_called_once()
        client.bind_tools.assert_not_called()
        messages = self.client.get(url + "/" + sid, headers=ALICE).json["items"]
        self.assertEqual([m["content"] for m in messages], [prompt, "Reviewed"])
        wid = reply.json["workflow_id"]
        with connect(app.config["AI_DATABASE"]) as db:
            checkpoint = PostgresSaver(db).get({"configurable": {"thread_id": wid}})
        state = checkpoint["channel_values"]
        self.assertEqual(
            (state["session_id"], state["plan"], state["specialist"]),
            (sid, "specialist", "react_express"),
        )
        self.assertEqual((state["evidence"], state["searches_left"]), ([], 3))
        detail = self.client.get(BASE + "/tokens/workflows/" + wid, headers=ALICE).json
        usage = [r for r in detail["rows"] if r["usage_source"] == "provider"]
        self.assertEqual(
            [(r["agent_role"], r["total_tokens"]) for r in usage],
            [("react_express", USAGE["total_tokens"])],
        )

        def monitor(view, user=ALICE, **options):
            response = self.client.post(
                BASE + "/react-node/monitor",
                headers=user,
                json={"view": view, "workflow_id": wid, **options},
            )
            self.assertEqual(response.status_code, 200, response.text)
            self.assertNotIn(prompt, response.text)
            return response.json

        for view in ("trace", "logs", "activity", "tokens", "explorer"):
            (item,) = monitor(view)["items"]
            self.assertEqual(
                (item["session_id"], item["skill"], item["attempt"]), (sid, "web_review", "1")
            )
            self.assertEqual(item["review"], "ok")
        self.assertFalse(monitor("logs", levels=["Error"])["items"])
        self.assertFalse(monitor("trace", BOB)["items"])
        self.assertFalse(monitor("tokens", BOB)["usage"])
        self.assertNotEqual(monitor("status")["parser"], "unavailable")
        monitor("documents")
        (calls,) = monitor("tokens")["usage"]
        self.assertEqual((calls["calls"], calls["tokens"]), (1, USAGE["total_tokens"]))
        with connect(app.config["AI_DATABASE"]) as db:
            db.execute(
                """INSERT INTO ai_agent_token_usage(owner_id,workflow_id,step,provider,
              total_tokens,status,agent_role,usage_source,attempt)
              SELECT owner_id,workflow_id,'react_express','BMF',n,'error',
              'react_express','provider',2
              FROM ai_workflows CROSS JOIN (VALUES (7),(NULL)) t(n) WHERE workflow_id=%s""",
                (wid,),
            )
        (calls,) = monitor("tokens")["usage"]
        self.assertEqual(
            (calls["calls"], calls["tokens"], calls["missing"], calls["errors"]),
            (3, USAGE["total_tokens"] + 7, 1, 2),
        )
        detail = self.client.get(BASE + "/tokens/workflows/" + wid, headers=ALICE).json
        self.assertEqual(sum(r["total_tokens"] or 0 for r in detail["rows"]), calls["tokens"])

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
