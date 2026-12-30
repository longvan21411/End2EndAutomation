import json
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from langchain_core.messages import AIMessage

from app import app
from services.ai_agent.runner import broker, inspection
from tests import test_ai_browser as browser
from tests.test_ai_chat import ALICE, BASE, BOB, USAGE


@unittest.skipUnless(os.getenv("RUN_BROWSER_JOBS") == "1", "disposable browser")
class Monitor(unittest.TestCase):
    command = browser.Jobs.command
    approve = browser.Jobs.approve
    grant = browser.Inspection.grant
    url = browser.Inspection.url
    call = browser.Inspection.call

    def setUp(self):
        browser.Inspection.setUp(self)
        self.profile["tool"] = ["chat"]
        self.profile["ui_ux"].append("ui_knowledge_search")
        app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
        self.approve("delayed")
        self.grant()

    def monitor(self, view="trace", code=200, user=ALICE, **q):
        res = self.client.post(BASE + "/ui-ux/monitor", headers=user, json={"view": view, **q})
        self.assertEqual(res.status_code, code, res.text[:300])
        self.assertNotIn("confidential", res.text)
        self.assertNotIn("alice-key", res.text)
        self.assertNotIn("png", res.text)
        return res.json

    def test_correlation(self):
        self.assertEqual(self.monitor("tokens")["cost_usd"], 0)
        sid = self.client.post(BASE + "/sessions", headers=ALICE, json={"agent_id": "cfw"}).json[
            "session_id"
        ]
        self.addCleanup(self.client.delete, BASE + "/sessions/" + sid, headers=ALICE)
        self.factory.return_value.invoke.return_value = AIMessage(
            content="confidential", usage_metadata=USAGE
        )
        reply = self.client.post(
            BASE + "/chat",
            headers=ALICE,
            json={
                "session_id": sid,
                "message": "UI/UX critique of confidential navigation",
                "use_documents": False,
            },
        )
        self.assertEqual(reply.status_code, 200, reply.text)
        wid = reply.json["workflow_id"]
        body = {**self.payload, "operation_id": str(uuid4())}

        def launch(workflow=wid, code=202):
            res = self.client.post(
                self.url, headers={**ALICE, "X-AI-Workflow": workflow}, json=body
            )
            self.assertEqual(res.status_code, code, res.text[:150])
            return res.json.get("run_id")

        launch(str(uuid4()), 403)
        run = launch()
        self.assertEqual(run, launch())
        launch("", 403)
        inspection.work(self.db, app.config)
        for view in ("activity", "trace", "logs", "explorer", "tokens"):
            report = self.monitor(view, workflow_id=wid)
            self.assertEqual(report["total"], 2, report)
            self.assertEqual(report["usage"][0]["calls"], 1)
            self.assertEqual(report["usage"][0]["tokens"], 10)
            self.assertIsNone(report["cost_usd"])
            job = next(x for x in report["items"] if x.get("run_id"))
            self.assertEqual(job["outcome"], "passed")
            self.assertEqual(job["run_id"], run)
            self.assertEqual(job["session_id"], sid)
            self.assertEqual(job["status_code"], 202)
            self.assertTrue(job["message_id"])
            self.assertEqual(job["retries"], 0)
            step = next(x for x in report["items"] if x.get("event_id"))
            self.assertTrue(step["workflow_steps"])
            self.assertEqual(len(step["call_ids"]), 1)
        with patch.dict(app.config, AI_UI_MODEL_RATES='{"demo":[1,2]}'):
            self.assertAlmostEqual(self.monitor("tokens", workflow_id=wid)["cost_usd"], 0.000013)
        self.monitor(code=403, user=BOB, workflow_id=wid)
        self.monitor(code=403, project="fleat")
        self.assertEqual(self.monitor("documents")["items"], [])
        self.assertTrue(self.monitor("status")["workers"][0]["recent"])
        self.db.execute("DELETE FROM ai_worker_polls WHERE skill='ui_inspection'")
        self.assertFalse(self.monitor("status")["workers"])
        cancelled = self.call()["run_id"]
        self.call(cancelled, "cancel")
        timeout = self.call()["run_id"]
        self.db.execute("UPDATE ai_agent_jobs SET deadline=now() WHERE run_id=%s", (timeout,))
        broker.sweep(self.db)
        self.assertEqual(
            [r["outcome"] for r in self.monitor("logs", levels=["Error"])["items"]], ["timed_out"]
        )
        self.assertIn(
            "cancelled",
            [r["outcome"] for r in self.monitor("logs", levels=["Information"])["items"]],
        )
        self.assertEqual(self.monitor("logs", levels=["Unknown"])["total"], 0)
        partial = self.call()["run_id"]
        with patch.object(
            inspection,
            "execute_job",
            return_value=(
                "timed_out",
                {"coverage": "partial", "failure": "timeout", "private": "confidential"},
            ),
        ):
            inspection.work(self.db, app.config)
        timed = next(
            x for x in self.monitor("logs", levels=["Error"])["items"] if x["run_id"] == partial
        )
        self.assertEqual(timed["coverage"], "partial")
        self.assertEqual(timed["attempt"], 1)
        with patch.dict(app.config, AI_UI_INSPECTION_GRANTS="[]"):
            self.assertEqual(self.monitor()["total"], 1)
        self.db.execute("UPDATE ai_agent_jobs SET expires_at=now() WHERE run_id=%s", (run,))
        self.assertEqual(self.monitor(workflow_id=wid)["total"], 1)
