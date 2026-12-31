import json
import os
import unittest
from unittest.mock import patch
from uuid import UUID, uuid4

from app import app
from services.ai_agent.agents import project_interfaces as api
from tests import test_ai_web_profile as web
from tests.test_ai_chat import ALICE, BASE, BOB
from tests.test_cfw_code import IndexedFixture
from tests.test_cfw_knowledge import Corpus

DOC = {
    "operation_id": "chat",
    "method": "POST",
    "route": "/api/chat",
    "handler": "send",
    "authentication": "required",
    "status": 201,
    "request": {"message": "string", "note?": "string"},
    "response": {"answer": "string"},
}


class Checks(unittest.TestCase):
    def test_fields(self):
        self.assertEqual(
            api.differences(DOC["request"], {"message": "string"}, "request"), ([], [])
        )
        self.assertTrue(api.differences(DOC["request"], {"message": "number"}, "request")[0])
        self.assertTrue(api.differences(None, {}, "response")[1])
        for route in ["https://example.org", "//host/path", "/../demo"]:
            with self.assertRaises(ValueError):
                api.Operation(**{**DOC, "route": route})

    def test_dynamic_route_and_distinct_verbs(self):
        report = web.WebGraph().contract(
            server=web.SERVER.replace("router.post('/chat',send);", "router.post(prefix,send);")
        )
        report["mounted_routes"] = []
        op = api.Operation(**DOC)
        _, gaps = api.compare(op, report, {})
        self.assertIn("dynamic_route", gaps)
        self.assertIn("No resolved mounted handler.", gaps)
        self.assertNotEqual(api.route_pattern("/users/:id"), api.route_pattern("/users/new"))
        report = web.WebGraph().contract(
            web.CLIENT + "\nfetch('/api/chat')", web.SERVER + "\nrouter.get('/chat',send);"
        )
        report["mounted_routes"] = list(report["routes"].values())
        items, _ = api.compare(op, report, {})
        self.assertNotIn("Caller method differs", str(items))

    def test_prefix_params_and_redirect(self):
        server = web.SERVER.replace(
            "router.post('/chat',send);",
            "const child=express.Router(); router.use('/v1',child); child.post('/chat/:id',send);",
        ).replace(
            "res.status(201).json({reply:'secret'})", "res.redirect('https://example.org/private')"
        )
        with patch("socket.socket.connect", side_effect=AssertionError):
            report = web.WebGraph().contract(
                web.CLIENT.replace("/api/chat", "/api/v1/chat/12"), server
            )
        report["mounted_routes"] = list(report["routes"].values())
        op = api.Operation(**{**DOC, "route": "/api/v1/chat/{id}", "method": "GET"})
        items, gaps = api.compare(op, report, {})
        self.assertIn("Redirect not followed", gaps)
        self.assertIn("Handler method differs", str(items))
        self.assertIn("Caller method differs", str(items))
        self.assertNotIn("Mounted route differs", str(items))
        self.assertNotIn("example.org", str(items))
        self.assertEqual(len([i for i in items if i["kind"] == "mount"]), 2)
        changed = op.model_copy(update={"route": "/wrong"})
        self.assertIn("Mounted route differs", str(api.compare(changed, report, {})))


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "disposable Git and documents")
class Contracts(IndexedFixture, unittest.TestCase):
    extra_git_skills = ("git_repository_tree",)
    upload = Corpus.upload
    withdraw = Corpus.withdraw

    def test_revisions(self):
        doc = self.upload(json.dumps(DOC).encode(), uuid4().hex + ".md")
        self.did = doc["document_id"]
        self.addCleanup(self.client.delete, BASE + "/documents/" + self.did, headers=ALICE)
        skills = {
            **self.agent.skills,
            "react_express": ["api_contract_review", "express_route_analysis"],
        }
        self.agent = self.agent.model_copy(update={"skills": skills, "documents": [UUID(self.did)]})
        self.version = self.agent.configuration_version
        app.config["AI_USER_AGENTS"] = json.dumps([self.agent.model_dump(mode="json")])
        actions = ["sources.publish", "sources.search", "interfaces.read", "repository.read"]
        self.activate(actions, 1)
        self.reviewed(
            "sources",
            {
                "document_id": self.did,
                "document_revision": 1,
                "expected_revision": 0,
                "category": "api",
                "authority": "Synthetic owner",
                "audience": "owner",
                "expires_at": "2099-01-01T00:00:00Z",
            },
        )

        def read(status=200, actor=ALICE, **kw):
            return self.call(
                "interfaces/compare",
                {
                    "contract": {"document_id": self.did, "binding_revision": 1},
                    "operation_id": "chat",
                    **kw,
                },
                actor,
                status=status,
            )

        self.assertEqual(read()["match"], "documentation_only")
        read(403, BOB)
        read(404, operation_id="notFound")
        read(409, contract={"document_id": self.did, "binding_revision": 2})
        self.build({"Chat.tsx": web.CLIENT, "server.js": web.SERVER})
        first = self.snapshot
        result = read(snapshot=first)
        self.assertEqual(result["match"], "conflict")
        self.assertIn("response.answer missing", str(result))
        self.assertNotIn("secret", str(result))
        self.assertEqual(result["contract"]["document_id"], self.did)
        self.assertTrue(all(i["location"]["commit"] == first["commit"] for i in result["items"]))
        self.build({"server.js": web.SERVER.replace("reply:", "answer:")})
        read(409, snapshot=first)
        current = read(snapshot=self.snapshot)
        self.assertTrue(current["items"])
        self.assertFalse(any(i["differences"] for i in current["items"]))
        with patch.dict(os.environ, AI_GIT_TARGETS="[]"):
            denied = read(snapshot=self.snapshot)
            self.assertEqual(denied["match"], "documentation_only")
            self.assertNotIn("server.js", str(denied))
        self.activate(["repository.read", "sources.search", "sources.publish"], 2)
        read(403)
        self.assertEqual(self.read("file")["commit"], self.snapshot["commit"])
        self.activate(actions, 3)
        self.assertEqual(read(snapshot=self.snapshot), current)
        original = api.web_graph.build

        def revoke_git(*args, **kw):
            report = original(*args, **kw)
            os.environ["AI_GIT_TARGETS"] = "[]"
            return report

        with patch.dict(os.environ), patch.object(api.web_graph, "build", revoke_git):
            self.assertEqual(read(snapshot=self.snapshot), read())

        def revoke(*args, **kw):
            report = original(*args, **kw)
            self.withdraw()
            return report

        with patch.object(api.web_graph, "build", revoke):
            read(403, snapshot=self.snapshot)
        self.foreign(actions)
        read(403)
        self.factory.assert_not_called()
