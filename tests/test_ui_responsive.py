import json
import os
import unittest

from app import app
from services.ai_agent.runner import inspection, responsive
from tests import test_ai_browser as browser


class Matrix(unittest.TestCase):
    def test_partial(self):
        plan = responsive.matrix({"files": [{"breakpoints": ["620px", "48rem"]}]})
        self.assertTrue({619, 620, 621, 767, 768, 769} <= {c[0] for c in plan["cases"]})
        samples = [
            {"index": i, "available": i != 2, "findings": [], "scroll_regions": 0}
            for i, _ in enumerate(plan["cases"])
        ]
        status, report = responsive.evidence(
            json.dumps({"browser": "148", "results": samples}), plan, "test"
        )
        self.assertEqual(status, "blocked")
        self.assertEqual(report["missing"], 1)
        self.assertEqual(report["environments"][2]["status"], "unavailable")


@unittest.skipUnless(os.getenv("RUN_BROWSER_JOBS") == "1", "disposable browser")
class Responsive(unittest.TestCase):
    command = browser.Jobs.command
    approve = browser.Jobs.approve
    grant = browser.Inspection.grant
    url = browser.Inspection.url
    call = browser.Inspection.call
    setUp = browser.Inspection.setUp

    def test_project_boundary(self):
        (self.root / "apps/layout.css").write_text("@media(min-width:620px){aside{width:1500px}}")
        self.command("add", "apps/layout.css")
        self.command("commit", "-qm", "layout breakpoint")
        self.sha = self.command("rev-parse", "HEAD")
        self.target["revision"] = self.payload["revision"] = self.sha
        self.profile["ui_ux"].append(responsive.SKILL)
        app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
        self.approve("responsive-partial")
        self.grant()
        run = self.call(scenario=responsive.SCENARIO)["run_id"]
        inspection.work(self.db, app.config)
        row = self.call(run, "artifact")
        self.assertEqual(row["status"], "blocked", row)
        data = row["artifact"]
        self.assertEqual(data["missing"], 1)
        widths = {e["width"]: e["status"] for e in data["environments"] if e["mode"] == "default"}
        self.assertEqual([widths[w] for w in (619, 620, 621)], ["pass", "fail", "unavailable"])

    def test_layouts(self):
        self.payload["scenario"] = responsive.SCENARIO
        for mode in ("responsive-broken", "responsive-fixed"):
            self.approve(mode)
            self.grant()
            if mode.endswith("broken"):
                self.call(code=403)
                self.profile["ui_ux"].append(responsive.SKILL)
                app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
            run = self.call()["run_id"]
            inspection.work(self.db, app.config)
            row = self.call(run, "artifact")
            data = row["artifact"]
            self.assertEqual(data.get("coverage"), "complete", row)
            if mode.endswith("broken"):
                self.assertEqual(row["status"], "failed")
                self.assertTrue(
                    {"sidebar", "modal", "table", "composer", "send"}
                    <= {f["element"] for f in data["findings"]},
                    data,
                )
                self.assertTrue(any(len(f["environments"]) >= 3 for f in data["findings"]))
            else:
                self.assertEqual(data["findings"], [])
                self.assertEqual(row["status"], "passed")
                self.assertTrue(all(e["permitted_scrollers"] == 1 for e in data["environments"]))
