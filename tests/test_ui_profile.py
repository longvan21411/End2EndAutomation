import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from app import app
from services.ai_agent.storage.database import connect
from tests import test_ai_web_profile as web
from tests.test_ai_chat import ALICE, BASE, BOB


@unittest.skipUnless(os.getenv("RUN_AI_RAG"), "requires disposable PostgreSQL")
class Design(unittest.TestCase):
    command = web.Projects.command
    profile = web.Projects.profile
    grants = ["ui_review"]

    def setUp(self):
        web.Projects.setUp(self)
        for p in self.profiles:
            p["skills"]["ui_ux"] = self.grants
        app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)

    def add_files(self, files):
        for path, value in files.items():
            dest = self.root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(value)
        self.command("add", ".")
        self.command("commit", "-qm", "design")

    def call(self, agent="cfw", code=200, user=ALICE, endpoint="profiles", **params):
        res = self.client.post(
            BASE + f"/agents/{agent}/ui-ux/{endpoint}",
            headers=user,
            json={"repo": self.ids[agent], **params},
        )
        self.assertEqual(res.status_code, code, res.text)
        return res.json

    def test_scope(self):
        self.assertIn("no_visible_css", self.call()["limitations"])
        self.add_files(
            {
                "apps/ui/a.module.css": ".dark {color:red} @media(min-width: 768px) {}",
                "apps/api/style.css": '[data-theme="light"] {}',
                "apps/ui/theme.ts": "createTheme(config); throw Error('marker')",
                "apps/ui/a.stories.tsx": "",
                "apps/generated/a.css": ".generated{}",
                "apps/ui/a.min.css": "",
                "hidden/a.css": "",
                "apps/ui/App.tsx": "<ThemeProvider theme={x}/> ",
            }
        )
        self.profile()
        result = self.call()
        self.assertTrue(result["react_manifests"])
        self.assertIn("multiple_themes_unresolved", result["limitations"])
        self.assertIn("dynamic_configuration", result["limitations"])
        for key in ("hidden", "generated", "link/", "marker", "min.css"):
            self.assertNotIn(key, str(result))
        for key in ("768px", "ThemeProvider", "storybook", "module"):
            self.assertIn(key, str(result))
        self.assertFalse((self.root / "marker").exists())
        key = result["profile_id"]
        self.assertEqual(result, self.call(profile_id=key, revision=result["revision"]))
        self.call("fleat", 403, profile_id=key)
        self.call(user=BOB, code=403)
        self.call(code=409, revision=self.head)
        with patch.dict(os.environ, AI_GIT_TARGETS="[]"):
            self.call(code=403, profile_id=key)
        with connect(app.config["AI_DATABASE"]) as db:
            with db.transaction(force_rollback=True):
                db.execute("DROP TABLE ai_ui_project_profiles CASCADE")
                db.execute(
                    Path("services/ai_agent/storage/migrations/033_ui_profiles.sql").read_text()
                )
                self.assertTrue(db.execute("SELECT 1 FROM ai_agent_project_profiles").fetchone())
            self.assertTrue(
                db.execute(
                    "SELECT 1 FROM ai_ui_project_profiles WHERE profile_id=%s", (key,)
                ).fetchone()
            )

    def test_analysis(self):
        from services.ai_agent.agents import ui_system

        self.add_files({"apps/ui/theme.css": ":root {--space:1rem;} .box {gap:var(--space)}"})
        self.call(endpoint="design-system/ui_design_tokens", code=403)
        for p in self.profiles:
            p["skills"]["ui_ux"] = ["ui_review", *ui_system.SKILLS]
        app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
        for skill in ui_system.SKILLS:
            endpoint = "design-system/" + skill
            data = self.call(endpoint=endpoint)
            self.assertEqual(data, self.call(endpoint=endpoint))
            self.call("fleat", 403, endpoint=endpoint, profile_id=data["profile_id"])
        with connect(app.config["AI_DATABASE"]) as db:
            with db.transaction(force_rollback=True):
                db.execute("DROP TABLE ai_ui_design_systems")
                db.execute(
                    Path("services/ai_agent/storage/migrations/034_ui_systems.sql").read_text()
                )
                self.assertTrue(db.execute("SELECT 1 FROM ai_ui_project_profiles").fetchone())
            self.assertTrue(
                db.execute(
                    "SELECT 1 FROM ai_ui_design_systems WHERE fingerprint=%s",
                    (data["fingerprint"],),
                ).fetchone()
            )


class Static(unittest.TestCase):
    def test_rules(self):
        from services.ai_agent.agents.ui_system import analyze

        files = {
            "a.css": """:root {--base:1rem;--space:var(--base);--a:var(--b);--b:var(--a);}
.light {padding:var(--space);gap:var(--absent,var(--base));}
.dark {--base:2rem; padding:var(--base);background:url(img);}
.btn:hover {padding:2rem; color:var(--a);}
""",
            "a.tsx": '<Button variant="primary" disabled/>',
        }
        rules = {"css.padding": {"version": "v1", "values": ["1rem"], "exceptions": [".btn:hover"]}}
        result = analyze(files, "ui_design_system", rules)
        self.assertEqual(result, analyze(files, "ui_design_system", rules))
        self.assertEqual(result["unsupported"], 4)
        (finding,) = result["deviations"]
        self.assertEqual(finding["source"]["selector"], ".dark")
        self.assertEqual(finding["source"]["line"], 3)
        self.assertEqual(finding["rule"]["version"], "v1")
        self.assertEqual(result["components"][1]["variants"], ["primary"])
        self.assertIn("hover", result["components"][0]["states"])
        self.assertTrue(result["proposed_tokens"])
