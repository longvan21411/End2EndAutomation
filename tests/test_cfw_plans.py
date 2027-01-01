import os
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from app import app
from services.ai_agent.workflows import project_tasks as flow
from tests.test_ai_chat import ALICE, BASE, BOB
from tests.test_cfw_tests import ACTIONS, Baseline

GRANTS = [*ACTIONS, "plan.preview", "plan.execute", "plan.cancel"]


class Validation(unittest.TestCase):
    def test_reject_cycle_escalation_and_overflow(self):
        for roles in (
            ["git"],
            ["requirements", "requirements"],
            ["requirements", "edit"],
            ["requirements"] * 6,
        ):
            with self.assertRaises(ValueError):
                flow.graph.run_project_reads(roles, self.fail)

    def test_direct(self):
        calls = []
        flow.graph.run_project_reads(["requirements"], calls.append)
        self.assertEqual(calls, ["requirements"])


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "isolated project database")
class Lifecycle(Baseline, unittest.TestCase):
    def prepare(self):
        self.setup_project(GRANTS)
        session = self.client.post(BASE + "/sessions", headers=ALICE, json={"agent_id": "cfw"})
        self.assertEqual(session.status_code, 201, session.text)

        def cleanup():
            with flow.connect(app.config["AI_DATABASE"]) as db:
                db.execute(
                    "DELETE FROM ai_sessions WHERE session_id=%s", (session.json["session_id"],)
                )

        self.addCleanup(cleanup)
        self.request = {
            **self.query,
            "session_id": session.json["session_id"],
            "intent": "verification",
            "coverage": {**self.body, "configuration_version": self.version},
        }
        with patch.object(flow, "native", side_effect=AssertionError):
            self.plan = self.call("plans", self.request, status=201)
        self.pid = self.plan["plan_id"]
        self.path = "plans/" + self.pid
        self.key = uuid4().hex
        self.confirm = {"intent": "execute", "digest": self.plan["digest"]}

    def execute(self, status=200):
        return self.call(self.path + "/execute", self.confirm, key=self.key, status=status)

    def progress(self):
        response = self.client.get(
            self.base + self.path,
            headers=ALICE,
            query_string={"configuration_version": self.version},
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json["result"]

    def test_confirmation_recovery(self):
        self.prepare()
        self.call(self.path + "/execute", {**self.confirm, "digest": "0" * 64}, status=409)
        self.call(self.path + "/execute", self.confirm, BOB, status=404)
        self.call("plans", {**self.request, "roles": ["edit"]}, status=400)
        self.call(
            "plans",
            {**self.request, "baseline": str(uuid4()), "coverage": None, "intent": "baseline"},
            status=404,
        )
        self.assertFalse(self.progress()["confirmed"])
        pid = os.fork()
        if not pid:
            original = flow.store.finish

            def crash(*args):
                if original(*args):
                    os._exit(77)

            with patch.object(flow.store, "finish", crash):
                self.execute()
            os._exit(1)
        self.assertEqual(os.waitpid(pid, 0)[1], 77 << 8)
        first = self.progress()["items"][0]
        self.assertEqual(first["status"], "complete")
        result = self.execute()
        self.assertEqual(first, result["items"][0])
        self.assertEqual([t["status"] for t in result["items"]], ["complete", "complete"])
        self.assertEqual(result, self.execute())
        self.call(self.path + "/execute", self.confirm, status=409)
        with flow.connect(app.config["AI_DATABASE"]) as db:
            self.assertEqual(
                db.execute(
                    "SELECT count(*) AS n,count(usage_id) AS u FROM "
                    "ai_project_attempts WHERE plan=%s",
                    (self.pid,),
                ).fetchone(),
                {"n": 2, "u": 0},
            )
            db.execute("UPDATE ai_project_plans SET deadline=now() WHERE id=%s", (self.pid,))
        self.execute(409)
        self.activate(ACTIONS)
        self.execute(403)

    def test_offline_and_revocation(self):
        self.prepare()
        with patch.object(flow.project_tests, "read", side_effect=TimeoutError) as read:
            items = self.execute()["items"]
            self.assertEqual(read.call_count, 2)
        self.assertEqual([t["status"] for t in items], ["complete", "unavailable"])
        self.assertEqual(items[0]["finding"]["decision"], "approved")
        with patch.object(flow.project_requirements, "read", side_effect=flow.policy.Denied):
            item = self.progress()["items"][0]
            self.assertEqual(item["status"], "denied")
            self.assertNotIn("finding", item)

    def test_cancel_race(self):
        self.prepare()
        original = flow.native

        def cancel(*args):
            output = original(*args)
            self.call(self.path + "/cancel", {"intent": "cancel"})
            return output

        with patch.object(flow, "native", cancel):
            items = self.execute()["items"]
        self.assertEqual([t["status"] for t in items], ["cancelled", "cancelled"])
        self.execute(409)

    def test_fenced_lease_and_deadline(self):
        self.prepare()
        with patch.object(flow, "dispatch"):
            self.execute()
        with flow.connect(app.config["AI_DATABASE"]) as db:
            args = (db, self.pid, "requirements")
            self.assertEqual(flow.store.claim(*args, "first"), 1)
            self.assertIsNone(flow.store.claim(*args, "second"))
            db.execute("UPDATE ai_project_tasks SET lease=now() WHERE plan=%s", (self.pid,))
            self.assertEqual(flow.store.claim(*args, "second"), 2)
            self.assertFalse(flow.store.finish(*args, 1, "complete", "invalid"))
            db.execute("UPDATE ai_project_plans SET deadline=now() WHERE id=%s", (self.pid,))
            self.assertFalse(flow.store.finish(*args, 2, "complete", "late"))
        self.assertEqual([t["status"] for t in self.progress()["items"]], ["timed_out"] * 2)

    def test_cross_project_and_mid_run_revocation(self):
        self.prepare()
        response = self.client.get(
            self.base.replace("/cfw/", "/fleat/") + self.path,
            headers=ALICE,
            query_string={"configuration_version": self.version},
        )
        self.assertEqual(response.status_code, 404)
        original = flow.native

        def revoke(ctx, q, role):
            result = original(ctx, q, role)
            if role == "tests":
                self.activate(ACTIONS)
            return result

        with patch.object(flow, "native", revoke):
            self.execute(403)
        with flow.connect(app.config["AI_DATABASE"]) as db:
            self.assertEqual(len(flow.store.tasks(db, self.pid)), 2)

    def test_upgrade_rollback(self):
        migration = Path("services/ai_agent/storage/migrations/055_project_plans.sql")
        with flow.connect(app.config["AI_DATABASE"]) as db, db.transaction(force_rollback=True):
            db.execute("CREATE SCHEMA plan_upgrade")
            db.execute("SET LOCAL search_path TO plan_upgrade, public")
            db.execute("CREATE TABLE ai_principals(owner_id uuid PRIMARY KEY)")
            db.execute("INSERT INTO ai_principals VALUES (%s)", (uuid4(),))
            with self.assertRaises(RuntimeError), db.transaction():
                db.execute(migration.read_text())
                db.execute("SELECT * FROM plan_upgrade.ai_project_tasks")
                raise RuntimeError
            self.assertIsNone(
                db.execute(
                    "SELECT to_regclass('plan_upgrade.ai_project_plans') AS name"
                ).fetchone()["name"]
            )
            self.assertEqual(len(db.execute("SELECT * FROM ai_principals").fetchall()), 1)

    def test_direct_and_changed_preview(self):
        self.prepare()
        key = uuid4().hex
        direct = {**self.request, "intent": "baseline", "coverage": None}
        plan = self.call("plans", direct, key=key, status=201)
        self.assertEqual(self.call("plans", direct, key=key, status=201), plan)
        self.call("plans", self.request, key=key, status=409)
        result = self.call(
            "plans/" + plan["plan_id"] + "/execute", {"intent": "execute", "digest": plan["digest"]}
        )
        self.assertEqual([t["role"] for t in result["items"]], ["requirements"])
        source = self.call(
            "requirements/evidence", {"baseline_id": self.query["baseline"], "profile_revision": 1}
        )
        self.assertEqual(result["items"][0]["finding"]["decision"], source["decision"])

    def test_dependency_denied(self):
        self.prepare()
        with (
            patch.object(flow.project_requirements, "read", side_effect=flow.policy.Denied),
            patch.object(flow.project_tests, "read") as child,
        ):
            items = self.execute()["items"]
        self.assertEqual([t["status"] for t in items], ["denied", "skipped"])
        child.assert_not_called()
