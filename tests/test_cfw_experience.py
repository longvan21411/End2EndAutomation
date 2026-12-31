import json
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from app import app
from services.ai_agent.agents import project_experience as exp
from services.ai_agent.runner import accessibility, broker, inspection, responsive
from services.ai_agent.storage import chat
from services.ai_agent.storage.database import connect
from tests import test_ai_web_profile as web
from tests.test_ai_chat import ALICE, BOB
from tests.test_cfw_code import IndexedFixture

BUILD = "sha256:" + "b" * 64
ROLES = {
    "react_express": ["api_contract_review", "express_route_analysis", "react_state_analysis"],
    "ui_ux": ["ui_review", accessibility.SKILL, responsive.SKILL],
}
ACTIONS = ["policy.read", "repository.read", "experience.read"]


def seed(agent, subject, snapshot):
    target = {
        "repo": snapshot["repository_id"],
        "project": agent.id,
        "revision": snapshot["commit"],
        "client": "Chat.tsx",
        "app": BUILD,
        "runner": "sha256:" + "d" * 64,
    }
    app.config.update(
        AI_BROWSER_TARGETS=json.dumps([target]),
        AI_UI_INSPECTION_GRANTS=json.dumps([{**target, "subject": subject}]),
    )
    result = {}
    with connect(app.config["AI_DATABASE"]) as db:
        for scenario in (responsive.SCENARIO, accessibility.SCENARIO):
            req = inspection.Submit(
                repo=target["repo"],
                revision=target["revision"],
                ref="main",
                operation_id=uuid4(),
                scenario=scenario,
            )
            job = inspection.submit(
                db, chat.principal(db, subject), subject, agent, req, app.config, "test"
            )
            row = db.execute(
                """UPDATE ai_agent_jobs SET status='running',started_at=now(),attempt=1
            WHERE run_id=%s RETURNING *""",
                (job["run_id"],),
            ).fetchone()
            data = row["artifact"]
            if scenario == responsive.SCENARIO:
                samples = [
                    {
                        "index": i,
                        "available": True,
                        "scroll_regions": 0,
                        "findings": [{"rule": "obscured-focus", "element": "send"}]
                        if not i
                        else [],
                    }
                    for i, _ in enumerate(data["matrix"]["cases"])
                ]
                status, evidence = responsive.evidence(
                    json.dumps({"browser": "148", "results": samples}),
                    data["matrix"],
                    row["scenario_digest"],
                )
            else:
                status, evidence = accessibility.evidence(
                    json.dumps(
                        {
                            "browser": "148",
                            "engine": "4.10.3",
                            "checks": [
                                {"rule": "button-name", "element": "send", "status": "fail"}
                            ],
                        }
                    ),
                    row["scenario_digest"],
                )
            broker.finish(db, row["run_id"], status, {**data, **evidence})
            result[scenario] = str(row["run_id"])
    return result


class Timeline(unittest.TestCase):
    def test_events(self):
        report = web.WebGraph().contract()
        req = exp.Trace(
            configuration_version="a" * 64,
            snapshot={"repository_id": str(uuid4()), "ref": "main"},
            build=BUILD,
            component="Chat",
            journey_id="click",
        )
        events, gaps = exp.timeline(report, req, "Chat.tsx")
        self.assertEqual([e["line"] for e in events], [8, 4, 9, 6, 6, 8])
        self.assertIn("response_field_missing", gaps)
        self.assertFalse(exp.timeline(report, req, "Other.tsx")[0])
        report["traces"] *= 2
        self.assertFalse(exp.timeline(report, req, "Chat.tsx")[0])


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "disposable UI records")
class Experience(IndexedFixture, unittest.TestCase):
    extra_git_skills = ("git_repository_tree",)

    def test_read(self):
        self.build({"Chat.tsx": web.CLIENT, "server.js": web.SERVER})
        self.agent = self.agent.model_copy(update={"skills": {**self.agent.skills, **ROLES}})
        self.version = self.agent.configuration_version
        app.config["AI_USER_AGENTS"] = json.dumps([self.agent.model_dump(mode="json")])
        self.activate(ACTIONS, 1)
        runs = seed(self.agent, "alice", self.snapshot)
        run = runs[accessibility.SCENARIO]

        def read(status=200, actor=ALICE, **kw):
            return self.call(
                "experience/trace",
                {
                    "snapshot": self.snapshot,
                    "component": "Chat",
                    "build": BUILD,
                    "journey_id": "Enter",
                    "inspection_id": run,
                    **kw,
                },
                actor,
                status=status,
            )

        read(403, BOB)
        read(409, build="sha256:" + "e" * 64)
        read(409, snapshot={**self.snapshot, "commit": "0" * 40})
        read(400, media=True)
        with patch.object(broker, "enqueue", side_effect=AssertionError):
            result = read()
            self.assertEqual(result["inspection"]["status"], "failed")
            self.assertIn("button-name", str(result))
            self.assertNotIn("secret", str(result))
            self.assertNotIn("screenshot", str(result))
            self.assertEqual(result, read())
            self.assertTrue(
                read(inspection_id=runs[responsive.SCENARIO], viewport=320)["inspection"][
                    "findings"
                ]
            )
        self.activate(["repository.read"], 2)
        read(403)
        self.activate(ACTIONS, 3)
        self.assertEqual(read(), result)
        with patch.dict(app.config):
            original = exp.timeline

            def revoke(*a):
                app.config["AI_UI_INSPECTION_GRANTS"] = "[]"
                return original(*a)

            with patch.object(exp, "timeline", revoke):
                read(403)
        with connect(app.config["AI_DATABASE"]) as db:
            db.execute("UPDATE ai_agent_jobs SET expires_at=now() WHERE run_id=%s", (run,))
        read(403)
        self.foreign(ACTIONS)
        read(403)
        self.factory.assert_not_called()
