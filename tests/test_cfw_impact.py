import os
import unittest
from unittest.mock import patch

from services.ai_agent.agents import project_impact as impact
from tests.test_ai_chat import BOB
from tests.test_cfw_code import IndexedFixture
from tests.test_requirement_traceability import Graph

FILES = {
    "timeout.py": "TIMEOUT = 200\n",
    "api.py": "from timeout import TIMEOUT\ndef request(): return TIMEOUT\n",
    "component.py": "from api import request\n",
    "test_component.py": "import component\n",
}
ACTIONS = ["repository.read", "impact.read"]


class Ranking(unittest.TestCase):
    def test_order(self):
        data = {
            "changes": [
                {"path": "old.py", "kind": "deleted"},
                {"path": "api.py", "old_path": "a.py", "kind": "renamed"},
            ],
            "items": [{"path": "api.py", "chain": [{"target": "api.py"}]}],
            "tests": [],
        }
        rows, gaps = impact.rank(data, 2, 2)
        self.assertEqual([r["path"] for r in rows], ["api.py", "old.py"])
        self.assertFalse(gaps)
        self.assertTrue(impact.rank(data, 2, 1)[1])
        view = {
            "partial": False,
            "edges": [
                {
                    "relation": "commit",
                    "source": {"requirement_id": "r"},
                    "endpoint": "commit/x",
                    "stale": False,
                    "evidence": {"path": "a.py", "repository": "repo", "revision": "rev"},
                }
            ],
        }
        self.assertIn(
            "requirement/r",
            impact.related(view, [{"commit": "rev", "repository_id": "repo"}], rows, 2, 5)[0],
        )


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "disposable baseline")
class Links(Graph, unittest.TestCase):
    def test_baseline(self):
        self.baseline()
        code = self.git()
        self.link(0, code)
        self.link(0, self.artifact("timeout"))

        def project():
            view = self.post("/traceability", self.query)
            pins = [{"commit": code["revision"], "repository_id": code["repository"]}]
            return impact.related(view, pins, [{"path": "demo.py"}], 4, 20)[0]

        self.assertEqual(project()["case/timeout"], 1)
        self.edit()
        self.assertFalse(project())


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "disposable Git")
class Impact(IndexedFixture, unittest.TestCase):
    extra_git_skills = ("git_impact_analysis",)

    def test_compare(self):
        self.activate(ACTIONS, 1)
        self.build(FILES)
        self.command("branch", "-f", "baseline")
        base = {**self.snapshot, "ref": "baseline"}
        self.build({"timeout.py": "TIMEOUT = 300\n"})
        body = {"base": base, "head": self.snapshot}
        path = "impact/compare"
        result = self.call(path, body)
        self.assertEqual(
            self.command("diff", "--name-only", "baseline", "main"), result["items"][0]["path"]
        )
        self.assertEqual(result["items"][-1]["chain"], list(FILES))
        self.assertEqual(result["candidate_tests"], ["test_component.py"])
        self.call(path, body, BOB, status=403)
        self.activate(["repository.read"], 2)
        self.call(path, body, status=403)
        self.activate(ACTIONS, 3)
        self.assertEqual(self.call(path, body), result)
        original = impact.rank

        def revoke(*args):
            os.environ["AI_GIT_TARGETS"] = "[]"
            return original(*args)

        with patch.dict(os.environ), patch.object(impact, "rank", revoke):
            self.call(path, body, status=403)
        self.command("commit", "--allow-empty", "-qm", "drift")
        self.call(path, body, status=409)
        self.foreign(ACTIONS)
        self.call(path, body, status=403)
