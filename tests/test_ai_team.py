import json
import os
import unittest
from threading import Barrier
from unittest.mock import Mock, patch
from uuid import uuid4

from app import app
from services.ai_agent.agents import registry, team
from services.ai_agent.agents.system import api, research, tool
from services.ai_agent.rag import ingest
from services.ai_agent.schemas import ChatRequest
from tests import test_ai_chat
from tests.test_ai_agent import BASE
from tests.test_ai_chat import ALICE

QUESTION = "Show deployment documentation from the README and check all three live probes."


class TeamTests(unittest.TestCase):
    def test_website_crawl_registration(self):
        roles = registry.catalog({})["system"]
        crawl = [role for role in roles if role["name"] == "Website Crawl"]
        self.assertEqual([role["id"] for role in crawl], ["website_crawl"])
        self.assertEqual(crawl[0]["skills"], [])
        self.assertNotIn("kb_url", registry.SYSTEM)

    def test_profile_configuration(self):
        profile = registry.CFW.model_dump(mode="json")
        for invalid in [
            {"id": "api"},
            {"id": "website_crawl"},
            {"skills": {**registry.CFW.skills, "website_crawl": ["import"]}},
            {"max_attempts": 4},
            {"model_timeout_seconds": 0},
            {"id": "general"},
            {"skills": registry.CORE},
            {"skills": {**registry.CORE, "research": ["chat_memory"]}},
            {"skills": {**registry.CORE, "research": ["calculator"]}},
            {"documents": ["not-a-document"]},
        ]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                registry.profiles(json.dumps([{**profile, **invalid}]), "alice")
        with self.assertRaises(ValueError):
            registry.profiles(json.dumps([profile, profile]), "alice")
        self.assertEqual(list(registry.profiles("[]", "alice")), ["general"])

    def test_contracts(self):
        from services.ai_agent.agents.contracts import STEPS, AgentInput, AgentOutput
        from services.ai_agent.agents.skills import MANAGEMENT_ONLY

        workflow = {step[0] for step in STEPS.values()}
        self.assertTrue(MANAGEMENT_ONLY.isdisjoint(workflow))
        self.assertEqual(set(registry.SYSTEM), workflow | MANAGEMENT_ONLY)
        for role in MANAGEMENT_ONLY:
            self.assertFalse(registry.SYSTEM[role].SKILLS)
        self.assertFalse(any(role in MANAGEMENT_ONLY for role, _ in registry.SKILLS))
        identity = {"owner_id": "alice", "session_id": "session", "sequence": 1}
        with self.assertRaises(ValueError):
            AgentInput(step="api", attempt=1, state=identity)
        for step, patch_data in [
            ("plan_turn", {"plan": "team", "team": {"tasks": ["execute"]}}),
            (
                "plan_turn",
                {"plan": "team", "team": {"tasks": ["api", "api"], "probes": ["health"]}},
            ),
            ("api", {"api_calls": [], "approved": True}),
            ("review", {"review_outcome": "invalid"}),
            ("tools", {"results": []}),
        ]:
            with self.subTest(step=step), self.assertRaises(ValueError):
                AgentOutput(step=step, updates=patch_data)

    def test_plans(self):
        for text, tasks in [
            ("Explain readiness", ["research"]),
            ("Check /livez now", ["api"]),
            (QUESTION, ["research", "api"]),
            ("Check the database", []),
            ("Check health at https://unapproved.invalid", []),
            ("Explain health and check it now with product 1", ["research", "api", "lookup"]),
        ]:
            payload = ChatRequest(session_id=uuid4(), message=text)
            self.assertEqual(team.plan(payload)["tasks"], tasks)
        self.assertIsNone(team.plan(ChatRequest(session_id=uuid4(), message="Hello")))

    def test_false_citations(self):
        db = Mock()
        db.execute.return_value.fetchone.return_value = {
            "excerpt": "Deploy safely",
            "source": "README.md",
            "locator": {"line_start": 15},
        }
        ref = {
            "document_id": str(uuid4()),
            "revision": 1,
            "chunk_id": "2",
            "source": "README.md",
            "line_start": 15,
        }
        candidate = {"citation": ref, "digest": team.digest("Deploy safely")}
        self.assertEqual(team.verify(db, 1, True, candidate), "Deploy safely")
        self.assertIsNone(team.verify(db, 1, True, candidate, registry.CFW))
        for forged in [
            {**candidate, "digest": team.digest("Invented")},
            {**candidate, "citation": {**ref, "line_start": 999}},
            {**candidate, "citation": {**ref, "source": "private"}},
        ]:
            self.assertIsNone(team.verify(db, 1, True, forged))

    def test_bad_probes_and_permissions(self):
        allowed = set(team.PROBES)
        with patch.object(
            api, "read_probe", side_effect=[(503, "healthy"), (200, "starting"), TimeoutError()]
        ):
            calls = team.api(app, team.PROBES, allowed)
        checked = team.review_calls(calls, allowed)
        self.assertEqual([c["status"] for c in checked], ["unverified", "unverified", "timeout"])
        self.assertTrue(all(c["result"] is None for c in checked))
        with patch.object(api, "read_probe") as read:
            self.assertEqual(team.api(app, ["health"], set())[0]["status"], "denied")
            read.assert_not_called()


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh")
class Integration(unittest.TestCase):
    setUp = test_ai_chat.ChatTests.setUp

    def ask(self, message=QUESTION):
        sid = self.client.post(BASE + "/sessions", headers=ALICE, json={}).json["session_id"]
        body = {"message": message, "session_id": sid}
        headers = {**ALICE, "Idempotency-Key": str(uuid4())}
        reply = self.client.post(BASE + "/chat", headers=headers, json=body)
        self.assertEqual(reply.status_code, 200, reply.text)
        replay = self.client.post(BASE + "/chat", headers=headers, json=body)
        self.assertEqual(reply.json, replay.json)
        self.factory.assert_not_called()
        return reply.json

    def test_parallel(self):
        barrier = Barrier(3, timeout=5)

        def together(fn):
            def run(*args):
                barrier.wait()
                return fn(*args)

            return run

        with (
            patch.object(research, "research", together(research.research)),
            patch.object(api, "api", together(api.api)),
            patch.object(tool, "lookup_tool", together(tool.lookup_tool)),
        ):
            reply = self.ask(QUESTION + " Also look up item 2.")
        self.assertEqual(reply["citations"][0]["source"], "README.md")
        self.assertIn("deploy", reply["answer"].lower())
        self.assertIn("[1]", reply["answer"])
        self.assertEqual(reply["issues"], [])
        for path, status in team.PROBES.values():
            self.assertIn(f"GET {path} returned HTTP 200 and {status}", reply["answer"])
        events = self.client.get(
            BASE + "/workflows/" + reply["workflow_id"] + "/history", headers=ALICE
        ).json["items"]
        logs = {e["role"]: e["agent_io"] for e in events}
        self.assertEqual(logs["planner"]["output"]["tasks"], ["research", "api", "lookup"])
        self.assertEqual(logs["tool"]["input"], {"tool": "get_item", "id": 2})
        self.assertEqual(len(logs["api"]["output"]["probes"]), 3)
        self.assertGreater(logs["research"]["output"]["candidates"], 0)
        self.assertEqual(logs["reviewer"]["output"]["verdict"], "accepted")
        self.assertEqual(logs["response"]["output"]["answer_characters"], len(reply["answer"]))
        self.assertNotIn(QUESTION, str(events))
        self.assertCountEqual(
            [(e["step"], e["role"]) for e in events],
            [
                ("plan_turn", "planner"),
                ("research", "research"),
                ("api", "api"),
                ("lookup", "tool"),
                ("review", "reviewer"),
                ("respond", "response"),
            ],
        )
        self.assertTrue(
            all(e["duration_ms"] >= 0 and e["usage"]["total_tokens"] == 0 for e in events)
        )

    def test_lookup_timeout(self):
        with patch.object(tool, "lookup_tool", side_effect=TimeoutError):
            result = self.ask(QUESTION + " Also look up item 2.")
        self.assertTrue(result["citations"])
        self.assertEqual(result["answer"].count("HTTP 200"), 3)
        self.assertIn("get_item (timeout)", result["answer"])

    def test_partial(self):
        with patch("services.ai_agent.rag.retrieve.search", side_effect=ingest.Unavailable):
            result = self.ask()
        self.assertEqual(result["citations"], [])
        self.assertEqual(result["issues"], [{"code": "missing_evidence"}])
        self.assertEqual(result["answer"].count("HTTP 200"), 3)
        with patch.object(
            api, "read_probe", side_effect=[(200, "healthy"), (503, "alive"), (200, "starting")]
        ):
            result = self.ask()
        self.assertTrue(result["citations"])
        self.assertEqual(result["answer"].count("returned HTTP 200"), 1)
        self.assertEqual(len(result["issues"]), 2)
        self.assertNotIn("starting", result["answer"])
        self.assertEqual(self.ask("Check the database.")["answer"], team.CLARIFY)
