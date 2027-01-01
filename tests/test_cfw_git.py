import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import app
from services.ai_agent.agents import project_git as git
from services.ai_agent.agents import registry
from services.ai_agent.git import indexing
from tests import test_git_agent as native
from tests.test_ai_chat import ALICE, BASE, BOB
from tests.test_cfw_policy import Fixture


class Inputs(unittest.TestCase):
    def test_limits(self):
        body = {
            "configuration_version": "a" * 64,
            "repository_id": "00000000-0000-0000-0000-000000000000",
            "operation": "file",
            "ref": "main",
            "path": "a.py",
        }
        for invalid in [
            {"path": "../file"},
            {"ref": "--help"},
            {"start": 0},
            {"limit": 101},
            {"operation": "git_stage"},
            {"base": "xyz"},
            {"operation": "compare"},
        ]:
            with self.assertRaises(ValueError):
                git.Evidence(**{**body, **invalid})


class Setup(Fixture):
    extra_git_skills = ()
    command = native.Repositories.command

    def setUp(self):
        super().setUp()
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        target = native.fixture(self.root, "alice")
        target.update(project=self.project, refs=["main", "baseline"])
        self.enterContext(patch.dict(os.environ, AI_GIT_TARGETS=json.dumps([target])))
        self.command("branch", "baseline")
        self.command("mv", "README.md", "guide.md")
        (self.root / "demo.py").write_text("def calculate():\n    return 42\n")
        self.command("add", ".")
        self.command("commit", "-qm", "second")
        self.head = self.command("rev-parse", "HEAD")
        self.agent = self.agent.model_copy(
            update={
                "skills": {
                    **self.agent.skills,
                    "git": [*git.SKILLS.values(), indexing.SKILL, *self.extra_git_skills],
                }
            }
        )
        self.version = self.agent.configuration_version
        app.config["AI_USER_AGENTS"] = json.dumps(
            [a.model_dump(mode="json") for a in (self.agent, registry.FLEAT)]
        )
        self.activate(["repository.read"])
        self.url = BASE + "/agents/" + self.project + "/git/repositories"
        saved = self.client.post(
            self.url + "/save",
            headers=ALICE,
            json={
                "name": "demo",
                "branch": "main",
                "options": ["source", "history", "documentation"],
                **{k: target[k] for k in ("provider", "locator", "paths", "refs", "subjects")},
            },
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        self.rid = saved.json["repository_id"]

    def read(self, operation, status=200, user=ALICE, **kwargs):
        return self.call(
            "repository/evidence",
            {
                "operation": operation,
                "ref": "main",
                "path": "demo.py",
                "repository_id": self.rid,
                **kwargs,
            },
            user,
            status=status,
        )


@unittest.skipUnless(os.getenv("RUN_CHAT_POSTGRES") == "1", "disposable PostgreSQL")
class Reads(Setup, unittest.TestCase):
    def test_history(self):
        self.assertEqual(self.read("file", start=2, limit=1)["items"][0]["text"], "    return 42\n")
        self.assertEqual(
            self.read("history")["items"][0]["change_id"],
            self.command("log", "-1", "--format=%H", "--", "demo.py"),
        )
        diff = self.read("compare", path="guide.md", base="baseline")
        change = diff["items"][0]
        self.assertEqual(change["kind"], "renamed")
        for key in ("before", "after"):
            pin = change[key]
            self.assertEqual(self.command("show", pin["commit"] + ":" + pin["path"]), "hello")
        self.read("file", 403, user=BOB)
        self.read("file", 403, ref="private")
        self.read("file", 403, path=".env")
        self.read("file", 403, start=99)
        self.read("file", 409, commit="0" * 40)
        self.assertEqual(self.command("status", "--porcelain"), "")
        self.assertEqual(self.command("rev-parse", "HEAD"), self.head)
        self.factory.assert_not_called()
        self.activate([], 1)
        self.read("file", 403)

    def test_cross_project_and_mid_read_change(self):
        previous = git.browse.execute

        def move(*args):
            result = previous(*args)
            self.command("commit", "--allow-empty", "-qm", "moved")
            return result

        with patch.object(git.browse, "execute", move):
            self.read("history", 409)
        self.assertNotEqual(self.read("history")["commit"], self.head)
        fleet = self.agent.model_copy(update={"id": "fleat_" + self.project})
        app.config["AI_USER_AGENTS"] = json.dumps([fleet.model_dump(mode="json")])
        self.base = BASE + "/agents/" + fleet.id + "/expert/"
        self.version = fleet.configuration_version
        self.activate(["repository.read"])
        self.read("history", 403)

    def test_revoke(self):
        execute = git.browse.execute

        def revoke(*args):
            result = execute(*args)
            os.environ["AI_GIT_TARGETS"] = "[]"
            return result

        with patch.object(git.browse, "execute", revoke):
            self.read("file", 403)
        self.read("history", 403)


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "disposable index")
class Indexed(Setup, unittest.TestCase):
    def test_movement(self):
        self.read("symbol", 409, query="calculate")
        built = self.client.post(
            self.url + "/" + self.rid + "/index", headers=ALICE, json={"ref": "main"}
        )
        self.assertEqual(built.status_code, 200, built.text)
        match = self.read("symbol", query="calculate")
        self.assertEqual(match["index"], "current")
        self.assertIn("calculate", match["items"][0]["definitions"])
        self.command("commit", "--allow-empty", "-qm", "moved")
        self.read("symbol", 409, query="calculate", commit=self.head)
        self.read("symbol", 409, query="calculate")
        self.assertEqual(self.read("file")["index"], "missing or stale")
