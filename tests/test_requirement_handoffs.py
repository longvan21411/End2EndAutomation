"""Independent reads, replay and grant changes for specialist evidence."""

import json
import multiprocessing
import os
import subprocess
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from app import app
from services.ai_agent.agents import requirement_handoffs as handoffs
from tests.test_requirement_traceability import Graph


def replay(config, q, key):
    fixture = Integration()
    fixture.setUp()
    try:
        fixture.catalog = []
        fixture.git()
        fixture.adapter.file.return_value = b"function View(){\n return <button/>; }"
        app.config.update(config)
        return fixture.post("/handoffs", q, key=key)
    finally:
        fixture.doCleanups()


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "requires Docker Compose")
class ComposeSettings(unittest.TestCase):
    def test_inventory_environment(self):
        values = {
            "AI_REQUIREMENT_EVIDENCE": '[{"key":"view"}]',
            "AI_REQUIREMENT_OBSERVATIONS": '[{"key":"layout"}]',
        }
        env = {k: v for k, v in os.environ.items() if k not in values}
        env["POSTGRES_PASSWORD"] = "fixture"
        for overrides in ({}, values):
            rendered = subprocess.check_output(
                [
                    "docker",
                    "compose",
                    "--env-file",
                    "/dev/null",
                    "-f",
                    "compose.yaml",
                    "--profile",
                    "ai",
                    "config",
                    "--format",
                    "json",
                ],
                env={**env, **overrides},
            )
            api = json.loads(rendered)["services"]["api"]["environment"]
            for name in values:
                self.assertEqual(api[name], overrides.get(name, "[]"))


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "disposable PostgreSQL")
class Integration(Graph, unittest.TestCase):
    def setup_review(self):
        self.baseline()
        code = self.git()
        code["path"] = "view.tsx"
        design = self.artifact("layout", "design")
        self.adapter.file.return_value = b"function View(){\n return <button/>; }"
        profiles = json.loads(app.config["AI_USER_AGENTS"])
        profiles[0]["skills"].update(react_express=["web_review"], ui_ux=["ui_review"])
        app.config["AI_USER_AGENTS"] = json.dumps(profiles)
        deadline = (datetime.now(UTC) + timedelta(minutes=2)).isoformat()
        tasks = [
            {"role": role, "key": a["key"], "digest": a["digest"]}
            for role, a in [("git", code), ("react_express", code), ("ui_ux", design)]
        ]
        q = {
            "profile_revision": 1,
            "purpose": "implementation_review",
            "approved": True,
            "source": self.members[0],
            "deadline": deadline,
            "tasks": tasks,
        }
        observations = [
            {
                **t,
                "subject": "alice",
                "project": "cfw",
                "source": q["source"],
                "expires": deadline,
                "trace_id": "fixture-" + t["role"],
                "observation": text,
                "conclusion": conclusion,
            }
            for t, text, conclusion in [
                (tasks[1], "View renders a button.", "supports"),
                (tasks[2], "Button has no accessible name.", "contradicts"),
            ]
        ]
        self.enterContext(
            patch.dict(app.config, AI_REQUIREMENT_OBSERVATIONS=json.dumps(observations))
        )
        return q

    def test_review(self):
        q = self.setup_review()
        key = "review-evidence"
        r = self.post("/handoffs", q, key=key)
        self.assertTrue(r["conflict"])
        self.assertEqual(r["usage_ids"], [])
        git, web, ui = r["results"]
        self.assertEqual(git["citation"]["revision"], self.adapter.resolve("main"))
        self.assertEqual(web["citation"]["path"], "view.tsx")
        self.assertEqual(ui["citation"]["key"], "layout")
        config = {
            k: app.config[k]
            for k in ("AI_USER_AGENTS", "AI_REQUIREMENT_EVIDENCE", "AI_REQUIREMENT_OBSERVATIONS")
        }
        with multiprocessing.get_context("spawn").Pool(1) as worker:
            self.assertEqual(worker.apply_async(replay, (config, q, key)).get(35), r)
        self.assertEqual(self.post("/handoffs", q, key=key), r)
        self.post("/handoffs", {**q, "tasks": q["tasks"][:1]}, 409, key=key)
        app.config["AI_REQUIREMENT_OBSERVATIONS"] = "[]"
        self.post("/handoffs", q, 403, key=key)
        partial = self.post("/handoffs", q)
        self.assertEqual(
            [t["state"] for t in partial["results"]], ["complete", "unavailable", "unavailable"]
        )
        self.edit()
        self.post("/handoffs", q, 409, key=key)

    def test_deadline_preserves_completed_evidence(self):
        q = self.setup_review()
        key = "partial-deadline"
        deadline = datetime.fromisoformat(q["deadline"])
        read = handoffs.read
        with patch.object(handoffs, "datetime") as clock:
            clock.now.return_value = deadline - timedelta(seconds=1)

            def expire_during_second_read(resolver, source, task, config):
                result = read(resolver, source, task, config)
                if task.role == "react_express":
                    clock.now.return_value = deadline
                return result

            with patch.object(handoffs, "read", side_effect=expire_during_second_read) as calls:
                receipt = self.post("/handoffs", q, key=key)
            self.assertEqual(receipt["state"], "partial")
            self.assertEqual(
                [r["state"] for r in receipt["results"]],
                ["complete", "timed_out", "timed_out"],
            )
            self.assertEqual(receipt["results"][0]["citation"]["path"], "view.tsx")
            self.assertEqual(
                [call.args[2].role for call in calls.call_args_list],
                ["git", "react_express", "git"],
            )
            self.post("/handoffs", q, 409, key=key)

    def test_limits(self):
        q = self.setup_review()
        for change in (
            {"approved": False},
            {"parent": "cycle"},
            {"tasks": q["tasks"] * 2},
            {"tasks": [{**q["tasks"][0], "operation": "write"}]},
        ):
            self.post("/handoffs", {**q, **change}, 400)
        with patch.object(handoffs, "read", side_effect=TimeoutError):
            self.assertEqual(self.post("/handoffs", q)["results"][0]["state"], "timed_out")
        expired = {**q, "deadline": datetime.now(UTC).isoformat()}
        self.assertEqual(self.post("/handoffs", expired)["results"][0]["state"], "timed_out")
        profiles = json.loads(app.config["AI_USER_AGENTS"])
        del profiles[0]["skills"]["ui_ux"]
        app.config["AI_USER_AGENTS"] = json.dumps(profiles)
        q["tasks"].append({**q["tasks"][0], "role": "excel"})
        r = self.post("/handoffs", q)
        self.assertEqual(
            [t["state"] for t in r["results"]], ["complete", "complete", "denied", "denied"]
        )
        read = handoffs.read

        def revoke(*args):
            result = read(*args)
            self.configure(grant=False)
            return result

        self.addCleanup(self.configure)
        with patch.object(handoffs, "read", revoke):
            self.post("/handoffs", q, 403)
