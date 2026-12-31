import os
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from app import app
from services.ai_agent.agents import project_incidents as inc
from services.ai_agent.storage.database import connect
from tests.test_ai_chat import ALICE, BASE, BOB
from tests.test_cfw_builds import ACTIONS, ART, TIME, BuildFixture, manifest

GRANTS = [*ACTIONS, "incidents.read"]
END = "2026-01-01T02:00:00Z"


def incident():
    return {
        "incident_id": "outage",
        "build": ART,
        "environment": "qa",
        "run_id": "first",
        "requests": ["req-test-500", "req-hidden"],
        "clock_skew_seconds": 2,
        "events": [
            {
                "id": "recovery",
                "service": "api",
                "observed_at": "2026-01-01T01:00:00Z",
                "kind": "healthy",
            },
            {
                "id": "timeout",
                "service": "api",
                "observed_at": "2026-01-01T00:10:00Z",
                "kind": "failure",
            },
        ],
    }


class Checks(unittest.TestCase):
    def test_order(self):
        import json

        data = inc.Incident.model_validate_json(json.dumps(incident()))
        data.events.append(data.events[0])
        result = inc.timeline(
            data,
            {"status": "passed", "observed_at": TIME, "artifact": ART},
            [],
            datetime.fromisoformat(TIME),
            datetime.fromisoformat(END),
        )
        self.assertEqual([e["kind"] for e in result["items"]], ["deployment", "failure", "healthy"])
        self.assertEqual(result["confidence"], "low")
        data.events[-1] = data.events[0].model_copy(update={"kind": "failure"})
        with self.assertRaises(inc.Conflict):
            inc.timeline(data, None, [], datetime.fromisoformat(TIME), datetime.fromisoformat(END))
        with self.assertRaises(ValueError):
            inc.Incident.model_validate_json(json.dumps({**incident(), "stack": "private"}))


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "disposable traces")
class Investigation(BuildFixture, unittest.TestCase):
    def test_timeline(self):
        snap = {"repository_id": self.rid, "ref": "main", "commit": self.head}
        pipeline = self.publish(manifest(snap), GRANTS)
        pin = self.publish(incident(), GRANTS, "incident")
        for project, key in [(self.project, "req-test-500"), ("fleat", "req-hidden")]:
            sid = self.client.post(
                BASE + "/sessions", headers=ALICE, json={"agent_id": project}
            ).json["session_id"]
            with connect(app.config["AI_DATABASE"]) as db:
                db.execute(
                    """INSERT INTO ai_request_traces
                (request_id,owner_id,session_id,method,path,status_code,created_at)
                SELECT %s,owner_id,session_id,'GET','private',500,clock_timestamp()
                FROM ai_sessions WHERE session_id=%s""",
                    (key, sid),
                )
        body = {
            "incident": pin,
            "pipeline": pipeline,
            "snapshot": snap,
            "since": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
            "until": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
            "build": ART,
        }
        path = "incidents/analyze"
        result = self.call(path, body)
        self.assertIn("request/req-test-500", result["supporting"])
        self.assertNotIn("req-hidden", str(result))
        self.assertNotIn("private", str(result))
        self.call(path, body, BOB, status=403)
        self.activate(ACTIONS, 3)
        self.call(path, body, status=403)
        self.activate(GRANTS, 4)
        self.assertEqual(self.call(path, body), result)
        original = inc.timeline

        def revoke(*args):
            self.withdraw()
            return original(*args)

        with patch.object(inc, "timeline", revoke):
            self.call(path, body, status=403)
        self.foreign(GRANTS)
        self.call(path, body, status=403)
