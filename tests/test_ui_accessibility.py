"""Selected WCAG observations on disposable builds, with separate review records."""

import json
import os
import shutil
import unittest
from pathlib import Path

from app import app
from services.ai_agent.runner import accessibility as audit
from services.ai_agent.runner import broker, inspection
from tests import test_ai_browser as browser
from tests.test_ai_chat import ALICE, BOB


class Contract(unittest.TestCase):
    def test_missing_and_unsafe(self):
        report = {"browser": "148", "engine": "4.10.3", "checks": []}
        status, result = audit.evidence(json.dumps(report), "binding")
        self.assertEqual(status, "blocked")
        self.assertEqual(result["counts"]["unavailable"], len(audit.RULES))
        for extra in [
            {"engine": "latest"},
            {"checks": [{"rule": "unknown", "element": "composer", "status": "fail"}]},
            {"checks": [{"rule": "label", "element": "private text", "status": "fail"}]},
        ]:
            with self.assertRaises(ValueError):
                audit.evidence(json.dumps(report | extra), "binding")


@unittest.skipUnless(os.getenv("RUN_BROWSER_JOBS") == "1", "requires disposable browser")
class Accessibility(unittest.TestCase):
    command = browser.Jobs.command
    approve = browser.Jobs.approve
    grant = browser.Inspection.grant
    url = browser.Inspection.url
    call = browser.Inspection.call

    def setUp(self):
        browser.Inspection.setUp(self)
        shutil.copyfile("tests/browser/accessibility.html", self.stage / "accessibility.html")
        self.payload["scenario"] = audit.SCENARIO

    def scan(self, mode):
        self.approve(mode)
        self.grant()
        run = self.call()["run_id"]
        self.assertEqual(str(inspection.work(self.db, app.config)), run)
        data = self.call(run, "artifact")
        self.assertFalse(data["cleanup_pending"])
        self.assertIn("checks", data["artifact"], data)
        self.assertEqual(broker.digest(data["artifact"]), data["artifact_digest"])
        return run, data["artifact"], data["manual"]

    def test_fixtures(self):
        self.approve("a11y-broken")
        self.grant()
        self.call(code=403)
        self.profile["ui_ux"].append(audit.SKILL)
        app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
        for mode in ("a11y-broken", "a11y-fixed", "a11y-modal", "a11y-frame"):
            run, data, manual = self.scan(mode)
            self.assertEqual(data["engine"], "axe-core 4.10.3")
            self.assertEqual(set(manual["outstanding"]), audit.MANUAL.keys())
            checks = {(i["rule"], i["status"]) for i in data["checks"]}
            if mode == "a11y-modal":
                self.assertIn(("aria-dialog-name", "fail"), checks)
                self.assertIn(("dialog-focus", "fail"), checks)
                self.assertIn(("tab-order", "unavailable"), checks)
                continue
            if mode == "a11y-frame":
                self.assertIn(("scope", "unavailable"), checks)
                self.assertEqual(data["coverage"], "partial")
                break
            broken = mode == "a11y-broken"
            for rule in ("label", "color-contrast", "tab-order", "escape-focus"):
                self.assertIn((rule, "fail" if broken else "pass"), checks)
            self.assertIn(("live-feedback", "needs_review" if broken else "pass"), checks)
            self.assertIn(("error-association", "fail" if broken else "inapplicable"), checks)
            self.assertNotIn("Missing value", str(data))
            if broken:
                for item in data["checks"]:
                    if item["status"] == "fail":
                        for key in ("criterion", "element", "impact", "fix", "fingerprint"):
                            self.assertTrue(item[key])
                continue
            path = self.url + "/" + run + "/reviews"
            entry = {
                "task": "keyboard",
                "browser": "Chromium 148",
                "technology": "Keyboard",
                "observation": "Test fixture observation",
                "outcome": "pass",
            }
            for user, body, code in [
                (BOB, entry, 403),
                (ALICE, entry | {"reviewer": "other"}, 400),
                (ALICE, entry, 200),
                (ALICE, entry, 200),
            ]:
                res = self.client.post(path, headers=user, json=body)
                self.assertEqual(res.status_code, code, res.text[:160])
            result = self.call(run, "artifact")
            self.assertEqual(broker.digest(result["artifact"]), result["artifact_digest"])
            manual = result["manual"]
            self.assertEqual(len(manual["reviews"]), 1)
            self.assertEqual(manual["reviews"][0]["reviewer"], "alice")
            self.assertNotIn("keyboard", manual["outstanding"])
            self.assertIn("screen_reader", manual["outstanding"])
            with self.db.transaction(force_rollback=True):
                self.db.execute("DROP TABLE ai_ui_accessibility_reviews")
                self.db.execute(
                    Path(
                        "services/ai_agent/storage/migrations/036_ui_accessibility.sql"
                    ).read_text()
                )
                self.assertTrue(self.db.execute("SELECT 1 FROM ai_agent_jobs").fetchone())
            self.assertTrue(self.db.execute("SELECT 1 FROM ai_ui_accessibility_reviews").fetchone())
            with unittest.mock.patch.dict(app.config, AI_UI_INSPECTION_GRANTS="[]"):
                self.assertEqual(self.client.post(path, headers=ALICE, json=entry).status_code, 403)
                self.call(run, "artifact", 403)
            self.db.execute("UPDATE ai_agent_jobs SET expires_at=now() WHERE run_id=%s", (run,))
            broker.sweep(self.db)
            self.assertFalse(
                self.db.execute("SELECT 1 FROM ai_ui_accessibility_reviews").fetchone()
            )
