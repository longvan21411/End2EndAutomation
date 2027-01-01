import json
import os
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from app import app
from services.ai_agent.agents import project_evaluation as evaluation
from services.ai_agent.agents import project_report as report
from services.ai_agent.storage.database import connect
from tests.test_ai_chat import ALICE, BASE, BOB
from tests.test_cfw_policy import Fixture
from tests.test_cfw_tests import Baseline


def filters():
    day = datetime.now(UTC).date()
    return {
        "start": str(day - timedelta(days=1)),
        "end": str(day + timedelta(days=1)),
        "metric_version": "cfw-v1",
    }


def fixture(project, version):
    path = Path(__file__).with_name("fixtures") / "cfw-evaluation-v1.json"
    data = json.loads(path.read_text())
    return {**data, "project": project, "configuration_version": version, "approved": True}


class Counts(unittest.TestCase):
    def test_paired(self):
        data = fixture("cfw", "a" * 64)
        result = evaluation.compare(evaluation.Manifest.model_validate(data))
        self.assertEqual(result["candidate"]["recall_at_5"], 1)
        self.assertEqual(result["baseline"]["recall_at_5"], 0.5)
        self.assertEqual(result["baseline"]["missing"], 1)
        self.assertEqual(result["candidate"]["checks"]["passed"], 0)
        self.assertTrue(result["gaps"])
        data["labels"]["one"]["gold"] = ["different"]
        with self.assertRaises(ValueError):
            evaluation.Manifest.model_validate(data)

    def test_ledger(self):
        call = {
            "kind": "usage",
            "id": "a",
            "usage_source": "provider",
            "total_tokens": 12,
            "provider": "BMF",
        }
        rows = [
            call,
            call,
            dict(call, id="b", total_tokens=None),
            dict(call, id="c", usage_source="step"),
        ]
        totals = report.metrics(rows)
        self.assertEqual(
            totals["usage"],
            {
                "records": 2,
                "calls": 2,
                "known_tokens": 12,
                "missing": 1,
                "historical": 0,
                "providers": {"BMF": 2},
                "cost": None,
            },
        )
        self.assertIsNone(totals["completion_rate"])
        self.assertIsNone(totals["p95_ms"])
        self.assertEqual(report.usage([])["calls"], 0)

    def test_retry(self):
        first = {
            "kind": "attempt",
            "id": "t",
            "request_id": "r",
            "attempt": 1,
            "status": "unavailable",
            "duration_ms": 40,
        }
        totals = report.metrics([first, dict(first, attempt=2, status="complete")])
        self.assertEqual((totals["tasks"], totals["retries"], totals["requests"]), (1, 1, 1))


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "disposable ledger")
class Reports(Fixture, unittest.TestCase):
    def test_activity(self):
        query = "reports/query"
        export = "reports/export"
        f = filters()
        self.call(query, f, status=403)
        self.activate(["reports.read", "reports.export"])
        response = self.client.post(
            BASE + "/agents/fleat/expert/reports/query",
            headers=ALICE,
            json={**f, "configuration_version": self.version},
        )
        self.assertEqual(response.status_code, 409)
        self.call(query, {**f, "end": f["start"]}, status=400)
        self.call(query, {**f, "owner": "alice"}, status=400)
        self.assertEqual(self.call(query, f)["items"], [])
        sid = self.client.post(
            BASE + "/sessions", headers=ALICE, json={"agent_id": self.project}
        ).json["session_id"]
        response = self.client.post(
            BASE + "/chat", headers=ALICE, json={"session_id": sid, "message": "CANARY-REPORT"}
        )
        self.assertEqual(response.status_code, 200, response.text)
        with connect(app.config["AI_DATABASE"]) as db:
            row = db.execute(
                "SELECT workflow_id,owner_id FROM ai_workflows WHERE session_id=%s", (sid,)
            ).fetchone()
            wid = row["workflow_id"]

            def seed(attempt):
                db.execute(
                    """INSERT INTO ai_agent_token_usage(owner_id,workflow_id,event_id,
                   step,provider,total_tokens,attempt,status,usage_source)
                   SELECT %s,workflow_id,event_id,'test','BMF',17,%s,'error','provider'
                   FROM ai_workflow_events WHERE workflow_id=%s LIMIT 1""",
                    (row["owner_id"], attempt, wid),
                )

            seed(1)
            seed(2)
            expected = db.execute(
                """SELECT count(DISTINCT usage_id) n,sum(total_tokens) total
                FROM ai_agent_token_usage WHERE workflow_id=%s AND usage_source<>'step'""",
                (wid,),
            ).fetchone()
            data = self.call(query, f)
            self.assertNotIn("CANARY", str(data))
            self.assertGreaterEqual(expected["n"], 2)
            self.assertEqual(data["totals"]["usage"]["records"], expected["n"])
            self.assertEqual(data["totals"]["usage"]["known_tokens"], expected["total"])
            self.assertGreaterEqual(data["totals"]["failed_calls"], 2)
            self.assertEqual(data["links"][0]["workflow"], str(wid))
            body = {**f, "snapshot": data["snapshot"]}
            saved = self.call(export, body)
            self.assertNotIn("links", saved)
            self.assertNotIn(str(wid), str(saved))
            self.assertEqual(saved["totals"], data["totals"])
            self.assertEqual(self.call(query, f, BOB)["items"], [])
            self.call(export, body, BOB, status=409)
            self.assertFalse(self.call(query, {**f, "build": "sha256:" + "a" * 64})["items"])
            seed(3)
            self.call(export, body, status=409)
        with patch.object(report.policy, "head", side_effect=[(1, ["reports.read"]), (2, [])]):
            self.call(query, f, status=403)
        self.activate(["reports.read"], 1)
        self.call(export, body, status=403)
        self.assertFalse(self.call(query, f)["items"])

    def test_evaluation(self):
        self.activate(["reports.read", "evaluation.review"])
        key = "0" * 32
        url = self.base + "evaluations/" + key
        data = fixture(self.project, self.version)

        def get():
            app.config["AI_CFW_EVALUATIONS"] = json.dumps({key: data})
            return self.client.get(
                url, headers=BOB, query_string={"configuration_version": self.version}
            )

        with patch.dict(app.config):
            response = get()
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json["state"], "partial")
            self.assertNotIn("gold", response.text)
            data["project"] = "fleat"
            self.assertEqual(get().status_code, 404)
            data["project"] = self.project
            data["approved"] = False
            self.assertEqual(get().status_code, 404)
            app.config["AI_AGENT_APPROVERS"] = "alice"
            self.assertEqual(get().status_code, 403)
        body = {"category": "terms", "example": "sha256:" + "a" * 64, "expected_revision": 1}
        self.call(
            "evaluations/feedback", {**body, "consent": False, "intent": "propose"}, status=400
        )
        self.reviewed("evaluations/feedback", {**body, "consent": True})


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "disposable quality records")
class Quality(Baseline, unittest.TestCase):
    skills = (*Baseline.skills, "requirement_report")

    def test_native_quality(self):
        self.setup_project(["reports.read", "requirements.read"])
        q = {"profile_revision": 1}
        self.post("/drafts/" + self.members[0]["requirement_id"] + "/quality", q)
        native = self.post("/report", q)
        data = self.call("reports/query", {**filters(), **q})
        self.assertEqual(data["quality"]["checks"], len(native["trend"]))
        self.assertEqual(data["quality"]["findings"], sum(r["findings"] for r in native["trend"]))
        self.assertNotIn("200 ms", str(data))
        self.activate(["reports.read"])
        self.call("reports/query", {**filters(), **q}, status=403)
