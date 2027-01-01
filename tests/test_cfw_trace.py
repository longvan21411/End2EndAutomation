import json
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from app import app
from services.ai_agent.agents import project_trace as trace
from services.ai_agent.agents import registry
from services.ai_agent.storage.database import connect
from tests.test_ai_chat import BOB
from tests.test_cfw_builds import ART, END, TIME
from tests.test_cfw_tests import ACTIONS, Baseline

GRANTS = [*ACTIONS, "repository.read", "builds.read", "trace.read", "trace.confirm", "trace.export"]


class Traversal(unittest.TestCase):
    def test_walk(self):
        q = trace.Query(
            configuration_version="a" * 64,
            baseline=str(uuid4()),
            profile_revision=1,
            build=ART,
            environment="qa",
            root="b",
            direction="reverse",
        )
        rows = [
            {"source": "a", "target": "b", "stale": False},
            {"source": "b", "target": "a", "stale": False},
        ]
        self.assertEqual(trace.traverse(rows, q), (rows, False))
        q.limit = 1
        self.assertTrue(trace.traverse(rows, q)[1])


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "disposable baseline and decision table")
class Lifecycle(Baseline, unittest.TestCase):
    def test_links(self):
        self.setup_project(
            GRANTS,
            [
                "The server shall log errors.",
                "The client shall show errors.",
                "The service shall store requests.",
            ],
        )
        code = self.git()
        profiles = json.loads(app.config["AI_USER_AGENTS"])
        for p in profiles:
            p["skills"]["cicd"] = ["pipeline_review"]
        app.config["AI_USER_AGENTS"] = json.dumps(profiles)
        self.version = registry.configured(app.config["AI_USER_AGENTS"])[
            "cfw"
        ].configuration_version
        self.activate(GRANTS)
        code["subjects"].append("bob")
        self.artifact(
            "image",
            "build",
            build=ART,
            digest="b" * 64,
            revision=code["revision"],
            environment="qa",
            observed=TIME,
            expires=END,
            subjects=["alice", "bob"],
        )
        for i in range(2):
            self.link(i, code)
            case = self.artifact("case" + str(i))
            self.link(i, case)
            run = self.artifact(
                "run" + str(i),
                "run",
                case=case["key"],
                case_digest=case["digest"],
                build=ART if not i else "sha256:" + "c" * 64,
                observed=TIME,
                expires=END,
                outcome="passed",
                environment="qa",
            )
            self.link(i, run)
        path = "trace/query"
        decision = "trace/decisions"
        pair = {"source": "code", "target": "image"}
        preview = self.call("trace/preview", pair)
        proposal = {
            **pair,
            "expected_revision": 0,
            "outcome": "confirm",
            "rationale": "Matched build",
            "digest": preview["digest"],
            "intent": "propose",
        }
        did = self.call(decision, proposal)["decision_id"]
        self.assertEqual(self.call(path, self.body)["coverage"]["implementation"], 0)
        approval = {**proposal, "decision_id": did, "intent": "approve"}
        self.call(decision, approval, status=403)
        self.call(decision, approval, BOB)
        self.call(decision, {**approval, "intent": "apply"})
        result = self.call(path, self.body)
        self.assertEqual(
            result["coverage"], {"eligible": 3, "implementation": 2, "design": 2, "verified": 1}
        )
        with connect(app.config["AI_DATABASE"]) as db:
            row = db.execute(
                "SELECT count(*) AS n FROM ai_project_edges WHERE project='cfw' AND decision_id=%s",
                (did,),
            ).fetchone()
            self.assertEqual(row["n"], 1)
        self.call(decision, proposal, status=409)
        self.call(path, self.body, BOB, status=404)
        reverse = {**self.body, "root": "build/image", "direction": "reverse"}
        self.assertEqual(len(self.call(path, reverse)["items"]), 5)
        self.assertIsNone(self.call(path, {**reverse, "limit": 1})["coverage"])
        package = self.call("trace/export", reverse)["export"]
        digest = package.pop("digest")
        self.assertEqual(digest, trace.policy.digest(package))
        late = self.call("trace/export", {**self.body, "since": "2026-01-02T00:00:00Z"})
        self.assertEqual(late["coverage"]["verified"], 0)
        self.assertNotIn("run/run0", str(late))
        original = trace.matrix

        def revoke(*args):
            result = original(*args)
            app.config["AI_REQUIREMENT_EVIDENCE"] = "[]"
            return result

        with patch.dict(app.config), patch.object(trace, "matrix", revoke):
            self.call("trace/export", reverse, status=403)
        self.activate(ACTIONS)
        self.call(path, self.body, status=403)
        self.activate(GRANTS)
        self.assertEqual(self.call(path, self.body), result)
        self.edit()
        self.assertEqual(self.call(path, self.body)["coverage"]["implementation"], 1)
        self.reviewed(decision, {**proposal, "expected_revision": 1, "outcome": "withdraw"})
        self.assertEqual(self.call(path, self.body)["coverage"]["implementation"], 0)
        self.call(decision, proposal, status=409)
        self.base = self.base.replace("/cfw/", "/fleat/")
        self.version = registry.configured(app.config["AI_USER_AGENTS"])[
            "fleat"
        ].configuration_version
        self.activate(GRANTS)
        self.call(path, self.body, status=409)
