import os
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from app import app
from services.ai_agent.agents import project_tests as tests
from services.ai_agent.agents import registry, requirement_cases
from tests.test_ai_chat import ALICE, BASE, BOB
from tests.test_cfw_builds import ART, END, TIME
from tests.test_cfw_policy import Fixture
from tests.test_requirement_traceability import Graph

ACTIONS = ["requirements.read", "tests.read"]


def catalog(project, subject):
    def artifact(key, kind="case", **kw):
        return {
            "project": project,
            "subjects": [subject],
            "key": key,
            "kind": kind,
            "digest": "a" * 64,
            "revision": "1",
            **kw,
        }

    def run(key, case, build, outcome):
        return artifact(
            key,
            "run",
            case=case,
            case_digest="a" * 64,
            environment="qa",
            build=build,
            observed=TIME,
            expires=END,
            outcome=outcome,
        )

    return [
        artifact("timeout"),
        artifact("retry"),
        run("slow", "timeout", ART, "failed"),
        run("old", "retry", "sha256:" + "a" * 64, "passed"),
    ]


class Checks(unittest.TestCase):
    def test_native_receipts(self):
        ctx = Mock()
        run = catalog("cfw", "alice")[2]
        report = {
            "artifact_digest": run["digest"],
            "status": "failed",
            "finished_at": tests.datetime.fromisoformat(TIME),
            "artifact": {"results": {"one": "failed", "two": "passed"}},
        }
        run["key"] = "suite/" + str(uuid4())
        with patch.object(tests.suites, "control", return_value=report) as read:
            self.assertEqual(tests.receipt(ctx, "alice", {}, run), ["one"])
            self.assertEqual(read.call_args.args[5], "artifact")
            with self.assertRaises(tests.chat.Conflict):
                tests.receipt(ctx, "alice", {}, {**run, "digest": "b" * 64})
        run["key"] = "inspection/" + str(uuid4())
        report["artifact"] = {"build": ART, "checks": [{"status": "failed", "rule": "contrast"}]}
        with patch.object(tests.inspection, "control", return_value=report) as read:
            self.assertEqual(tests.receipt(ctx, "alice", {}, run), ["contrast"])
            with self.assertRaises(tests.chat.Conflict):
                tests.receipt(ctx, "alice", {}, {**run, "build": "sha256:" + "d" * 64})
            read.side_effect = tests.Unavailable
            with self.assertRaises(tests.policy.Denied):
                tests.receipt(ctx, "alice", {}, run)

    def test_counts(self):
        q = tests.Coverage(
            configuration_version="a" * 64,
            baseline=str(uuid4()),
            profile_revision=1,
            build=ART,
            environment="qa",
        )
        view = {"members": [{"requirement_id": "a"}], "partial": False, "edges": []}

        def result():
            return tests.matrix(view, q)

        self.assertIsNone(result()["eligible"])
        case, _, run, _ = catalog("p", "s")

        def add(a):
            view["edges"].append(
                {"source": view["members"][0], "relation": a["kind"], "evidence": a, "stale": False}
            )

        add(case)
        add({**run, "outcome": "passed"})
        add({**run, "key": "dup", "outcome": "passed"})
        self.assertEqual(result()["passed"], 1)
        q.environment = "prod"
        self.assertEqual(result()["passed"], 0)
        q.environment = "qa"
        add({**run, "key": "failure"})
        self.assertEqual(result()["items"][0]["status"], "unresolved")
        view["partial"] = True
        self.assertIsNone(result()["passed"])


class Baseline(Graph):
    skills = tuple(dict.fromkeys((*Graph.skills, *requirement_cases.ACCESS)))
    call = Fixture.call
    reviewed = Fixture.reviewed

    def activate(self, actions):
        revision = self.client.get(
            self.base + "policy",
            headers=ALICE,
            query_string={"configuration_version": self.version},
        ).json["result"]["revision"]
        Fixture.activate(self, actions, revision)

    def setup_project(self, actions=ACTIONS, lines=None):
        self.baseline(lines)
        self.base = BASE + "/agents/cfw/expert/"
        app.config["AI_AGENT_APPROVERS"] = "bob"
        self.version = registry.configured(app.config["AI_USER_AGENTS"])[
            "cfw"
        ].configuration_version
        self.activate(actions)
        self.body = {**self.query, "build": ART, "environment": "qa"}


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "disposable requirement graph")
class Matrix(Baseline, unittest.TestCase):
    def test_runs(self):
        self.setup_project()
        for a in catalog("cfw", "alice"):
            self.link(0, self.artifact(**a))
        path = "tests/coverage"
        result = self.call(path, self.body)
        self.assertEqual((result["passed"], result["eligible"]), (0, 2))
        self.assertEqual(result["excluded"][0]["reason"], "different build")
        self.assertEqual(sorted(i["status"] for i in result["items"]), ["failed", "missing"])
        self.call(path, self.body, BOB, status=404)
        self.activate(["requirements.read"])
        self.call(path, self.body, status=403)
        self.activate(ACTIONS)
        self.assertEqual(self.call(path, self.body), result)
        original = tests.matrix

        def revoke(*args):
            output = original(*args)
            app.config["AI_REQUIREMENT_EVIDENCE"] = "[]"
            return output

        with patch.dict(app.config), patch.object(tests, "matrix", revoke):
            self.call(path, self.body, status=403)
        self.base = self.base.replace("/cfw/", "/fleat/")
        self.version = registry.configured(app.config["AI_USER_AGENTS"])[
            "fleat"
        ].configuration_version
        self.activate(ACTIONS)
        self.call(path, self.body, status=409)
