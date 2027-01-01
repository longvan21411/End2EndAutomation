"""Use scripts/check-browser-jobs.sh for isolated Docker and PostgreSQL coverage."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from app import app
from services.ai_agent.runner import broker, browser
from services.ai_agent.storage.database import connect
from tests import test_ai_web_profile as profiles
from tests.test_ai_chat import ALICE, BASE, BOB

URL = BASE + "/agents/cfw/react-node/browser_debug"


class Boundary(unittest.TestCase):
    def test_reviewed_steps_only(self):
        payload = {
            "scenario": "chat-v1",
            "revision": "a" * 40,
            "repo": uuid4(),
            "operation_id": uuid4(),
            "trace_id": 0,
        }
        browser.Submit(**payload)
        for changes in (
            {"scenario": "custom"},
            {"url": "http://evil.invalid"},
            {"steps": ["eval"]},
            {"origin": "http://127.0.0.1:5000"},
            {"trace_id": -1},
        ):
            with self.assertRaises(ValueError):
                browser.Submit(**{**payload, **changes})
        with self.assertRaises(ValueError):
            browser.Event(kind="page_error", message="confidential")
        with self.assertRaises(ValueError):
            browser.Case(trigger="click", outcome="passed", events=[])


@unittest.skipUnless(os.getenv("RUN_BROWSER_JOBS") == "1", "isolated browser runner required")
class Jobs(unittest.TestCase):
    command = profiles.Projects.command

    def setUp(self):
        profiles.Projects.setUp(self)
        self.db = self.enterContext(connect(app.config["AI_DATABASE"]))
        self.profile = self.profiles[0]["skills"]
        self.profile["react_express"] = ["browser_debug", "api_contract_review"]
        app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
        shutil.copyfile("tests/browser/Chat.tsx", self.root / "apps/Chat.tsx")
        self.command("add", ".")
        self.command("commit", "-qm", "approved chat")
        self.sha = self.command("rev-parse", "HEAD")
        self.runner = os.environ["BROWSER_TEST_IMAGE"]
        self.stage = Path(self.enterContext(tempfile.TemporaryDirectory()))
        shutil.copyfile("tests/browser/server.cjs", self.stage / "server.cjs")
        subprocess.run(["node", "tests/browser/bundle.mjs", str(self.stage / "app.js")], check=True)
        self.target = {
            "project": "cfw",
            "repo": self.ids["cfw"],
            "revision": self.sha,
            "runner": self.runner,
            "client": "apps/Chat.tsx",
        }
        self.payload = {
            "scenario": "chat-v1",
            "revision": self.sha,
            "repo": self.ids["cfw"],
            "trace_id": 0,
        }
        self.enterContext(patch.dict(app.config, AI_BROWSER_TARGETS="[]"))

    def approve(self, mode):
        entry = json.dumps(["node", "/server.cjs", self.sha, mode])
        (self.stage / "Dockerfile").write_text(
            "FROM node:24-slim\nCOPY . /\nENTRYPOINT " + entry + "\n"
        )
        image = subprocess.check_output(
            ["docker", "build", "--network=none", "-q", str(self.stage)], text=True
        ).strip()
        self.addCleanup(subprocess.run, ["docker", "image", "rm", image], capture_output=True)
        self.target["app"] = image
        app.config["AI_BROWSER_TARGETS"] = json.dumps([self.target])

    def submit(self, code=202, **changes):
        res = self.client.post(
            URL, headers=ALICE, json={**self.payload, "operation_id": str(uuid4()), **changes}
        )
        self.assertEqual(res.status_code, code, res.text[:300])
        return res.json

    def control(self, run, action="status", code=200, user=ALICE):
        res = self.client.post(URL + "/" + run, headers=user, json={"action": action})
        self.assertEqual(res.status_code, code, res.text[:300])
        return res.json

    def execute(self, expected):
        submit = self.submit()
        run = submit["run_id"]
        self.assertEqual(str(browser.work(self.db, app.config)), run)
        row = self.control(run)
        self.assertFalse(row["cleanup_pending"])
        self.assertEqual(row["status"], expected, row)
        for name in broker.names(run):
            self.assertNotEqual(
                subprocess.run(
                    ["docker", "container", "inspect", name], capture_output=True
                ).returncode,
                0,
            )
        return run

    def test_scenarios(self):
        for mode, expected in [
            ("healthy", "passed"),
            ("slow", "passed"),
            ("blank", "failed"),
            ("unmount", "failed"),
            ("empty", "failed"),
            ("error", "failed"),
            ("redirect", "blocked"),
            ("offlist", "blocked"),
        ]:
            self.approve(mode)
            run = self.execute(expected)
            row = self.control(run, "artifact")
            self.assertEqual(row["sha"], self.sha)
            self.assertNotIn("private", str(row))
            data = row["artifact"]
            print(mode, data["browser"], row["scenario_digest"], row["status"], flush=True)
            self.assertEqual([case["trigger"] for case in data["cases"]], ["Enter", "click"])
            for case in data["cases"]:
                self.assertEqual(case["outcome"], expected)
                self.assertTrue(case["hops"][0]["render"])
                events = {e["kind"]: e for e in case["events"]}
                if expected == "blocked":
                    self.assertIn("blocked", events)
                else:
                    self.assertEqual(events["request"]["status"], 500 if mode == "error" else 200)
                    self.assertEqual(events["dom"]["visible"], expected == "passed")
                    self.assertEqual(events["dom"]["failed"], mode == "error")
                    self.assertEqual(events["dom"]["mounted"], mode != "unmount")
                    if mode == "error":
                        self.assertIn("console_error", events)
                        self.assertIn("line", events["page_error"])

    def test_authority_and_retention(self):
        self.submit(403)
        self.approve("healthy")
        self.submit(400, origin="http://127.0.0.1:5000")
        self.submit(403, trace_id=3)
        key = str(uuid4())
        run = self.submit(operation_id=key)["run_id"]
        self.assertEqual(run, self.submit(operation_id=key)["run_id"])
        self.assertEqual(self.control(run, "cancel")["status"], "cancelled")
        self.assertIsNone(browser.work(self.db, app.config))
        run = self.execute("passed")
        self.control(run, "artifact", 403, BOB)
        self.profile["react_express"] = ["api_contract_review"]
        app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
        self.control(run, "artifact", 403)
        self.submit(403)
        self.profile["react_express"].append("browser_debug")
        app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
        self.command("commit", "--allow-empty", "-qm", "move")
        self.control(run, "artifact", 409)
        self.db.execute("UPDATE ai_agent_jobs SET expires_at=now() WHERE run_id=%s", (run,))
        self.control(run, "artifact", 403)
        broker.sweep(self.db)
        self.assertIsNone(
            self.db.execute("SELECT 1 FROM ai_agent_jobs WHERE run_id=%s", (run,)).fetchone()
        )

    def test_worker_failures(self):
        self.approve("healthy")
        original = broker.execute

        def timeout(*args):
            return original(*args, timeout=0.01)

        with patch.object(broker, "execute", timeout):
            self.execute("timed_out")

        def interrupt(run, *args):
            calls = 0

            def cancel():
                nonlocal calls
                calls += 1
                if calls < 5:
                    return False
                broker.cancel(self.db, run)
                return True

            return original(run, *args[:-1], cancelled=cancel)

        with patch.object(broker, "execute", interrupt):
            self.execute("cancelled")
        abandoned = self.submit()["run_id"]
        self.assertEqual(str(broker.claim(self.db, "browser_debug")["run_id"]), abandoned)
        self.assertIsNone(broker.claim(self.db, "browser_debug"))
        self.db.execute("UPDATE ai_agent_jobs SET lease_until=now() WHERE run_id=%s", (abandoned,))
        broker.sweep(self.db)
        self.assertEqual(self.control(abandoned)["status"], "timed_out")
        self.assertFalse(self.control(abandoned)["cleanup_pending"])
        self.target["app"] = "sha256:" + "0" * 64
        app.config["AI_BROWSER_TARGETS"] = json.dumps([self.target])
        self.execute("blocked")


@unittest.skipUnless(os.getenv("RUN_BROWSER_JOBS") == "1", "isolated browser runner required")
class Inspection(unittest.TestCase):
    command = Jobs.command
    approve = Jobs.approve
    url = BASE + "/agents/cfw/ui-ux/inspections"

    def setUp(self):
        Jobs.setUp(self)
        self.profile.pop("react_express")
        self.profile["ui_ux"] = ["ui_review"]
        app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
        self.enterContext(patch.dict(app.config, AI_UI_INSPECTION_GRANTS="[]"))
        self.payload.pop("trace_id")
        self.payload["scenario"] = "inspect-v1"

    def grant(self):
        app.config["AI_UI_INSPECTION_GRANTS"] = json.dumps([{**self.target, "subject": "alice"}])

    def call(self, run="", action="status", code=None, **values):
        body = (
            {"action": action} if run else {**self.payload, "operation_id": str(uuid4()), **values}
        )
        res = self.client.post(self.url + ("/" + run if run else ""), json=body, headers=ALICE)
        self.assertEqual(res.status_code, code or (200 if run else 202), res.text[:300])
        return res.json

    def test_capture(self):
        from services.ai_agent.runner import inspection

        self.approve("delayed")
        self.call(code=403)
        self.grant()
        self.call(code=400, url="http://localhost:5000")
        self.call(code=403, revision="a" * 40)
        key = str(uuid4())
        run = self.call(operation_id=key)["run_id"]
        self.assertEqual(self.call(operation_id=key)["run_id"], run)
        self.assertEqual(str(inspection.work(self.db, app.config)), run)
        self.assertIsNone(inspection.work(self.db, app.config))
        data = self.call(run, "artifact")
        self.assertFalse(data["cleanup_pending"])
        self.assertEqual(data["status"], "passed", data)
        self.assertEqual(data["artifact"]["build"], self.target["app"])
        self.assertEqual(data["artifact"]["elements"][0]["name"], "Message")
        self.assertTrue(data["artifact"]["request_id"])
        app.config["AI_UI_INSPECTION_GRANTS"] = "[]"
        self.call(run, "artifact", 403)
        self.approve("hidden")
        self.grant()
        run = self.call()["run_id"]
        inspection.work(self.db, app.config)
        data = self.call(run, "artifact")
        self.assertEqual(data["status"], "failed", data)
        self.assertIn("hidden", str(data))
        self.assertNotIn("Private", str(data))

    def test_recovery(self):
        from services.ai_agent.runner import inspection

        self.approve("offlist")
        self.grant()
        run = self.call()["run_id"]
        self.assertEqual(self.call(run, "cancel")["status"], "cancelled")
        run = self.call()["run_id"]
        broker.claim(self.db, inspection.SKILL)
        self.db.execute("UPDATE ai_agent_jobs SET lease_until=now() WHERE run_id=%s", (run,))
        broker.sweep(self.db)
        self.assertEqual(self.call(run)["status"], "timed_out")
        for crash in [True, False]:
            run = self.call()["run_id"]
            if crash:
                with patch.object(broker, "execute", side_effect=RuntimeError):
                    inspection.work(self.db, app.config)
            else:
                inspection.work(self.db, app.config)
            result = self.call(run)
            self.assertEqual(result["status"], "blocked")
            self.assertFalse(result["cleanup_pending"])
