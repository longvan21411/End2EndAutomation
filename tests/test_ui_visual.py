import base64
import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from cryptography.fernet import Fernet
from PIL import Image, ImageDraw

from app import app
from services.ai_agent.runner import broker, inspection, media, visual
from tests import test_ai_browser as browser
from tests.test_ai_chat import ALICE, BASE, BOB


class Pixels(unittest.TestCase):
    def test_changes(self):
        image = Image.new("RGB", (256, 128), "white")
        ImageDraw.Draw(image).rectangle((12, 12, 60, 36), fill="blue")
        ImageDraw.Draw(image).text((90, 40), "Continue", fill="black")
        before = media.encode(image)
        self.assertEqual(visual.diff(before, before)["result"], "stable")
        for change in ("noise", "move", "hide"):
            other = image.copy()
            draw = ImageDraw.Draw(other)
            if change == "noise":
                draw.point((0, 0), fill=(254, 254, 254))
            elif change == "move":
                draw.rectangle((12, 12, 60, 36), fill="white")
                draw.rectangle((20, 12, 68, 36), fill="blue")
            else:
                draw.rectangle((90, 40, 170, 60), fill="white")
            report = visual.diff(before, media.encode(other), True)
            self.assertEqual(report["result"], "stable" if change == "noise" else "changed")
            self.assertEqual(bool(report["regions"]), change != "noise")
            self.assertTrue(report["overlay_png"])
        env = {
            "viewport": [256, 128],
            "scale": 1,
            "mask": "reviewed-v1",
            "masks": [],
            "theme": "light",
            "locale": "en-US",
            "custom_fonts": 0,
            "ready": True,
        }
        self.assertIsNone(visual.environment(dict(env, masks=[[0, 0, 250, 120]]), "148", "a"))
        self.assertIsNone(visual.environment(dict(env, custom_fonts=1), "148", "a"))
        self.assertNotEqual(
            visual.environment(env, "148", "a"), visual.environment(env, "148", "b")
        )


@unittest.skipUnless(os.getenv("RUN_BROWSER_JOBS") == "1", "disposable browser")
class Baselines(unittest.TestCase):
    command = browser.Jobs.command
    approve = browser.Jobs.approve
    grant = browser.Inspection.grant
    url = browser.Inspection.url
    call = browser.Inspection.call

    def setUp(self):
        browser.Inspection.setUp(self)
        self.profile["ui_ux"].extend([media.SKILL, visual.SKILL])
        app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
        self.enterContext(
            patch.dict(
                app.config,
                AI_UI_MEDIA_KEY=Fernet.generate_key().decode(),
                AI_UI_MEDIA_GRANTS="[]",
                AI_AGENT_APPROVERS="alice",
            )
        )
        self.payload["scenario"] = "capture-v1"
        self.builds = []
        self.policies = []

    def capture(self):
        run = self.call()["run_id"]
        inspection.work(self.db, app.config)
        row = self.call(run, "artifact")
        self.assertEqual(row["status"], "passed", row)
        handle = row["artifact"]["screenshot"]
        digest = self.db.execute(
            "SELECT digest FROM ai_ui_screenshots WHERE handle=%s", (handle,)
        ).fetchone()["digest"]
        return {"handle": handle, "digest": digest}

    def configure(self):
        self.approve("delayed")
        self.builds.append(dict(self.target))
        app.config["AI_BROWSER_TARGETS"] = json.dumps(self.builds)
        app.config["AI_UI_INSPECTION_GRANTS"] = json.dumps(
            [dict(t, subject="alice") for t in self.builds]
        )
        run = uuid4()
        try:
            sample = broker.execute(
                run,
                self.target["app"],
                self.runner,
                ["/inspect-v1", "ui_ux", self.sha, "capture-v1"],
                lambda: False,
            )
        finally:
            broker.cleanup(run)
        digest = sha256(base64.b64decode(json.loads(sample)["image"]["png"])).hexdigest()
        self.policies.append(dict(self.target, subject="alice", download=True, capture=digest))
        app.config["AI_UI_MEDIA_GRANTS"] = json.dumps(self.policies)

    def test_versions(self):
        self.configure()
        current = self.capture()

        def post(action, user=ALICE, **values):
            return app.test_client().post(
                BASE + "/agents/cfw/ui-ux/visual",
                json={**current, "action": action, **values},
                headers=user,
            )

        self.assertEqual(post("compare").json["result"], "uncomparable")
        self.assertEqual(post("compare", BOB).status_code, 403)
        with patch.dict(app.config, AI_AGENT_APPROVERS=""):
            self.assertEqual(post("approve", expected_version=0).status_code, 403)
        with ThreadPoolExecutor(2) as pool:
            results = list(
                pool.map(lambda _: post("approve", expected_version=0).status_code, range(2))
            )
        self.assertEqual(sorted(results), [200, 409])
        self.command("commit", "--allow-empty", "-qm", "next")
        self.sha = self.command("rev-parse", "HEAD")
        self.target["revision"] = self.payload["revision"] = self.sha
        self.configure()
        current = self.capture()
        result = post("compare", overlay=True)
        self.assertEqual(result.status_code, 200, result.text[:200])
        self.assertEqual(result.json["result"], "stable")
        self.assertNotEqual(result.json["revision"], result.json["baseline_revision"])
        self.assertEqual(post("approve", expected_version=1).json["version"], 2)
        self.assertEqual(post("rollback", expected_version=2, restore_version=1).json["version"], 3)
        self.assertEqual(len(post("history").json["history"]), 3)
        with self.db.transaction(force_rollback=True):
            self.db.execute("DROP TABLE ai_ui_visual_baselines")
            self.db.execute(
                Path("services/ai_agent/storage/migrations/037_ui_baselines.sql").read_text()
            )
            self.assertTrue(self.db.execute("SELECT 1 FROM ai_ui_screenshots").fetchone())
        self.db.execute(
            "UPDATE ai_agent_jobs SET expires_at=now() WHERE sha<>%s AND skill='ui_inspection'",
            (self.sha,),
        )
        self.assertEqual(post("compare").json["result"], "uncomparable")
        self.assertEqual(post("rollback", expected_version=3, restore_version=1).status_code, 403)
        self.db.execute("UPDATE ai_agent_jobs SET status='failed' WHERE sha=%s", (self.sha,))
        self.assertEqual(post("approve", expected_version=3).status_code, 409)
