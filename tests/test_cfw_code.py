import json
import os
import unittest
from unittest.mock import patch

from app import app
from services.ai_agent.agents import project_code as code
from tests.test_ai_chat import ALICE, BASE, BOB
from tests.test_cfw_git import Setup


class Syntax(unittest.TestCase):
    def test_syntax_matches(self):
        self.assertEqual(code.calls("a.py", "# run()\nrun()\nx.run()", "run"), [2, 3])
        self.assertEqual(code.calls("a.rb", "run()", "run"), [])
        self.assertEqual(code.calls("a.ts", "function bad( run()", "run"), [])
        self.assertEqual(code.calls("a.ts", "run(); // run()", "run"), [1])


class IndexedFixture(Setup):
    extra_git_skills = ("git_dependency_analysis",)

    def build(self, files):
        for name, text in files.items():
            (self.root / name).write_text(text)
        self.command("add", ".")
        self.command("commit", "-qm", "fixture")
        self.snapshot = {
            "repository_id": self.rid,
            "ref": "main",
            "commit": self.command("rev-parse", "HEAD"),
        }
        response = self.client.post(
            self.url + "/" + self.rid + "/index", headers=ALICE, json={"ref": "main"}
        )
        self.assertEqual(response.status_code, 200, response.text)

    def foreign(self, actions):
        fleet = self.agent.model_copy(update={"id": "fleat_" + self.project})
        app.config["AI_USER_AGENTS"] = json.dumps([fleet.model_dump(mode="json")])
        self.base = BASE + "/agents/" + fleet.id + "/expert/"
        self.version = fleet.configuration_version
        self.activate(actions)


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "disposable index")
class Navigation(IndexedFixture, unittest.TestCase):
    def test_pinned(self):
        actions = ["repository.read", "code.read"]
        self.activate(actions, 1)
        self.build(
            {
                "client.py": "from demo import calculate\nimport loop\ncalculate()\n",
                "loop.py": "import client\n",
                "other.py": "def calculate(): pass\n",
                "types.cs": "class A {\nvoid run(int x){}\nvoid run(string x){}\n}",
            }
        )

        def read(status=200, actor=ALICE, **kw):
            return self.call(
                "code/explain",
                {"snapshot": self.snapshot, "symbol": "calculate", **kw},
                actor,
                status=status,
            )

        read(403, BOB)
        read(400, depth=99)
        read(400, path="../demo.py")
        read(403, path=".env")
        read(400, path="demo.py", line=1, snapshot={**self.snapshot, "commit": None})
        self.assertEqual(len(read()["items"]), 2)
        self.assertGreater(len(read(symbol="run")["items"]), 1)
        self.assertEqual(read(symbol="A.run", path="types.cs", line=3)["items"][0]["line_start"], 3)
        self.assertFalse(read(symbol="unknown")["items"])
        result = read(path="demo.py", line=1)
        self.assertEqual(result["items"][0]["line_end"], 2)
        self.assertIn("Line 2 contains return syntax.", result["observations"])
        self.assertEqual(result["callers"], [{"path": "client.py", "line": 3}])
        self.assertEqual([c["path"] for c in result["consumers"]], ["client.py", "loop.py"])
        self.assertEqual(len(read(path="demo.py", depth=1)["consumers"]), 1)
        self.assertEqual(
            self.command("show", self.snapshot["commit"] + ":client.py").splitlines()[2],
            "calculate()",
        )
        self.activate(["repository.read"], 2)
        read(403)
        self.assertEqual(self.read("file")["index"], "current")
        self.activate(actions, 3)
        self.assertEqual(result, read(path="demo.py", line=1))
        with patch.dict(os.environ):
            original = code.calls

            def revoke(*args):
                os.environ["AI_GIT_TARGETS"] = "[]"
                return original(*args)

            with patch.object(code, "calls", revoke):
                read(403, path="demo.py")
        self.command("commit", "--allow-empty", "-qm", "advance")
        read(409)
        self.foreign(actions)
        read(403)
        self.factory.assert_not_called()
