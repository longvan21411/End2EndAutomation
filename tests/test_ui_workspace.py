import os
import subprocess
import unittest
from pathlib import Path
from threading import Event, Thread
from unittest.mock import patch

from werkzeug.serving import make_server

from app import app
from services.ai_agent.runner import inspection
from tests import test_ui_proposals as source
from tests.test_ai_chat import ALICE, BOB


@unittest.skipUnless(os.getenv("RUN_BROWSER_JOBS") == "1", "disposable browser")
class Workspace(unittest.TestCase):
    command = source.Proposals.command
    approve = source.Proposals.approve
    grant = source.Proposals.grant
    url = source.Proposals.url
    call = source.Proposals.call
    extra_skills = ("ui_knowledge_search",)
    setUp = source.Proposals.setUp

    def test_workspace(self):
        def load(code=200, user=ALICE, **values):
            res = self.client.post(
                self.url.removesuffix("inspections") + "workspace", headers=user, json=values
            )
            self.assertEqual(res.status_code, code, res.data[:180])
            return res.json

        self.assertEqual(load(user=BOB)["repositories"], [])
        load(403, BOB, repo=self.ids["cfw"])
        repo = load()["repositories"][0]["repo"]
        self.assertEqual(load(repo=repo)["total"], 1)
        self.assertEqual(load(repo=repo, status="passed")["total"], 0)
        empty = load(repo=repo, offset=10)
        self.assertEqual(empty["items"], [])
        self.assertEqual(empty["total"], 1)
        self.assertEqual(load(repo=repo)["items"][0]["run_id"], self.run_id)
        load(403, repo=self.ids["fleat"])
        path = self.url + "/" + self.run_id + "/triage"
        for fingerprint, code in [("0" * 64, 403), (self.finding, 200)]:
            res = self.client.post(
                path, headers=ALICE, json={"finding": fingerprint, "disposition": "assigned"}
            )
            self.assertEqual(res.status_code, code)
        with self.db.transaction(force_rollback=True):
            self.db.execute("DROP TABLE ai_ui_triage,ai_ui_lessons")
            self.db.execute(
                "ALTER TABLE ai_agent_jobs DROP COLUMN ui_workflow_id,DROP COLUMN started_at"
            )
            for migration in ("039_ui_lessons", "040_ui_triage", "041_ui_correlation"):
                self.db.execute(
                    Path(f"services/ai_agent/storage/migrations/{migration}.sql").read_text()
                )
            self.assertTrue(
                self.db.execute(
                    "SELECT 1 FROM ai_agent_jobs WHERE run_id=%s", (self.run_id,)
                ).fetchone()
            )
        self.assertEqual(
            self.call(self.run_id, "artifact")["reviews"][0]["disposition"], "assigned"
        )
        with patch.dict(app.config, AI_UI_INSPECTION_GRANTS="[]"):
            self.assertEqual(load(repo=repo)["items"], [])
            self.call(self.run_id, "artifact", 403)
        self.db.execute("UPDATE ai_agent_jobs SET expires_at=now() WHERE run_id=%s", (self.run_id,))
        self.assertEqual(load(repo=repo)["total"], 0)

    @unittest.skipUnless(os.getenv("RUN_UI_WORKSPACE"), "build web first")
    def test_browser(self):
        app.config["AI_EXPLORER_ADMINS"] = "alice"
        with make_server("127.0.0.1", 0, app, threaded=True) as server:
            thread = Thread(target=server.serve_forever)
            thread.start()
            stop = Event()

            def worker():
                while not stop.wait(0.2):
                    if self.db.execute(
                        """SELECT 1 FROM ai_agent_jobs WHERE project='cfw'
                    AND status='cancelled' AND repository_id=%s""",
                        (self.ids["cfw"],),
                    ).fetchone() and inspection.work(self.db, app.config):
                        break

            runner = Thread(target=worker)
            runner.start()
            try:
                subprocess.run(
                    ["npm", "test", "--", "ui-workspace.spec.ts"],
                    cwd="web",
                    check=True,
                    env={
                        **os.environ,
                        "TEST_ORIGIN": f"http://127.0.0.1:{server.server_port}",
                        "TEST_ACCESS": "alice-key",
                    },
                )
            finally:
                stop.set()
                runner.join()
                server.shutdown()
                thread.join()
