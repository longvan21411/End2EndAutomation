import json
import os
import subprocess
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from app import app
from services.ai_agent.runner import inspection, proposals_ui
from tests import test_ai_browser as browser
from tests.test_ai_chat import ALICE, BOB


@unittest.skipUnless(os.getenv("RUN_BROWSER_JOBS") == "1", "disposable browser")
class Proposals(unittest.TestCase):
    command = browser.Jobs.command
    approve = browser.Jobs.approve
    grant = browser.Inspection.grant
    url = browser.Inspection.url
    call = browser.Inspection.call

    def setUp(self):
        browser.Inspection.setUp(self)
        self.profile["ui_ux"].extend(proposals_ui.SKILLS)
        self.profile["ui_ux"].extend(getattr(self, "extra_skills", ()))
        app.config["AI_USER_AGENTS"] = json.dumps(self.profiles)
        self.enterContext(patch.dict(app.config, AI_AGENT_APPROVERS="alice"))
        self.approve("hidden")
        self.grant()
        self.run_id = self.call()["run_id"]
        inspection.work(self.db, app.config)
        self.finding = self.call(self.run_id, "artifact")["artifact"]["findings"][0]["fingerprint"]

    def post(self, action, code=200, user=ALICE, **values):
        res = self.client.post(
            self.url + "/" + self.run_id + "/designs",
            headers=user,
            json={"action": action, **values},
        )
        self.assertEqual(res.status_code, code, res.data[:180])
        if code == 200:
            self.assertIn("no-store", res.headers["Cache-Control"])
        return res

    def test_lifecycle(self):
        body = {
            "kind": "wireframe",
            "operation_id": str(uuid4()),
            "findings": [self.finding],
            "layout": "inline",
        }
        self.post("create", 403, BOB, **body)
        self.post("create", 403, **(body | {"findings": ["0" * 64]}))
        self.post("create", 400, assets=["https://invalid.test"], **body)
        self.post("create", 400, html="<script>", **body)
        first = self.post("create", **body).json
        self.assertEqual(first, self.post("create", **body).json)
        self.post("create", 409, **(body | {"layout": "stacked"}))

        def pointer(row):
            return {key: row[key] for key in ("proposal_id", "digest")}

        one = pointer(first)
        self.assertEqual(
            self.post("review", **one).json["current_evidence"][0]["fingerprint"], self.finding
        )
        self.post("export", 409, **one)
        self.post("reject", rationale="Needs more space", **one)
        self.post("approve", 409, rationale="Late approval", **one)
        second = self.post(
            "revise",
            **one,
            **(body | {"kind": "mockup", "layout": "stacked", "operation_id": str(uuid4())}),
        ).json
        two = pointer(second)
        third = self.post(
            "revise", **two, **(body | {"kind": "prototype", "operation_id": str(uuid4())})
        ).json
        three = pointer(third)
        self.assertEqual(third["version"], 3)
        self.assertEqual(third["specification"]["image_generation"], "unavailable")
        self.post("approve", 409, rationale="Stale approval", **two)
        self.post("approve", 400, rationale="<script>", **three)
        self.post("approve", 409, rationale="Bad digest", **(three | {"digest": "0" * 64}))
        with patch.dict(app.config, AI_AGENT_APPROVERS=""):
            self.post("approve", 403, rationale="No authority", **three)
        preview = self.post("preview", **three)
        self.assertEqual(sha256(preview.data).hexdigest(), third["preview_digest"])
        csp = preview.headers["Content-Security-Policy"]
        self.assertIn("sandbox;", csp)
        subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--network=none",
                "--read-only",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges",
                "--tmpfs=/tmp:rw,nosuid,nodev,noexec,size=96m,mode=1777",
                "--entrypoint",
                "/node",
                "-i",
                self.runner,
                "-e",
                Path("tests/browser/preview.cjs").read_text(),
            ],
            input=json.dumps({"html": preview.text, "csp": csp}),
            text=True,
            check=True,
            timeout=25,
        )
        self.post("approve", rationale="Ready for design handoff", **three)
        handoff = self.post("export", **three)
        self.assertIn("attachment", handoff.headers["Content-Disposition"])
        self.assertFalse(handoff.json["specification"]["code_authority"])
        with self.db.transaction(force_rollback=True):
            self.db.execute("DROP TABLE ai_ui_design_decisions,ai_ui_design_proposals CASCADE")
            self.db.execute(
                Path("services/ai_agent/storage/migrations/038_ui_proposals.sql").read_text()
            )
            self.assertTrue(self.db.execute("SELECT 1 FROM ai_agent_jobs").fetchone())
        self.assertEqual(self.post("review", **three).json["decision"], "approve")
        self.db.execute(
            "UPDATE ai_ui_design_proposals SET preview_digest='bad' WHERE proposal_id=%s",
            (three["proposal_id"],),
        )
        self.post("preview", 409, **three)
        self.db.execute(
            "UPDATE ai_ui_design_proposals SET expires_at=now() WHERE proposal_id=%s",
            (one["proposal_id"],),
        )
        self.post("review", 403, **one)
        with patch.dict(app.config, AI_UI_INSPECTION_GRANTS="[]"):
            self.post("review", 403, **two)
