import json
import os
import shutil
import unittest

from app import app
from services.ai_agent.runner import inspection, journey
from tests import test_ai_browser as browser


@unittest.skipUnless(os.getenv("RUN_BROWSER_JOBS") == "1", "disposable browser")
class Journeys(unittest.TestCase):
    command = browser.Jobs.command
    approve = browser.Jobs.approve
    grant = browser.Inspection.grant
    url = browser.Inspection.url
    call = browser.Inspection.call
    setUp = browser.Inspection.setUp

    def test_tasks(self):
        self.payload["scenario"] = journey.SCENARIO
        shutil.copyfile("tests/browser/journey.html", self.stage / "journey.html")
        for mode in ("journey-fixed", "journey-broken"):
            self.approve(mode)
            self.grant()
            self.call(code=400, steps=["delete"])
            self.call(code=400, feedback="raw")
            if mode == "journey-fixed":
                self.call(code=403)
                self.profile["ui_ux"].extend(journey.SKILLS)
            else:
                self.profile["ui_ux"] = ["ui_review", journey.SKILL]
            app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
            run = self.call()["run_id"]
            inspection.work(self.db, app.config)
            row = self.call(run, "artifact")
            data = row["artifact"]
            self.assertIn("journeys", data, data)
            if mode == "journey-fixed":
                self.assertEqual(row["status"], "passed", data["findings"])
                self.assertEqual(set(data["views"]), journey.SKILLS.keys() - {journey.SKILL})
                self.assertIn("confirmation", str(data["journeys"]))
                self.assertIn("abandoned", str(data["journeys"]))
                self.assertEqual(data["views"]["ux_review"]["completed"], 8)
            else:
                self.assertFalse(data["views"])
                self.assertEqual(row["status"], "failed")
                self.assertTrue(
                    {"interrupt", "duplicate", "navigation", "blank", "validation"}
                    <= {f["task"] for f in data["findings"]},
                    data["findings"],
                )
