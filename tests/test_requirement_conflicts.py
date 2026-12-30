"""Synthetic conflict reports and shared workspace fixtures."""

import os
import unittest
from pathlib import Path
from uuid import uuid4

from app import app
from services.ai_agent.agents import requirement_conflicts as rules
from services.ai_agent.storage.database import connect
from tests import test_requirement_quality as quality
from tests.test_ai_chat import ALICE, BOB

ROOT = quality.ROOT


class Comparisons(unittest.TestCase):
    def test_ranges_modes_and_uncertainty(self):
        def compare(a, b):
            return rules.compare(rules.parse(a), rules.parse(b))

        base = "When in normal mode, the client shall respond within 1 second."
        self.assertEqual(
            compare(base, base.replace("within 1 second", "more than 1000 ms"))[0], "confirmed"
        )
        self.assertIsNone(compare(base, base.replace("1 second", "500 ms")))
        self.assertIsNone(compare(base, base.replace("within 1 second", "at least 1000 ms")))
        other = base.replace("within 1 second", "over 2 seconds")
        self.assertIsNone(compare(base, other.replace("normal", "standby")))
        self.assertEqual(compare(base, other.split(", ")[1])[0], "possible")
        self.assertEqual(
            compare("The relay must be enabled.", "The relay must be disabled.")[0], "confirmed"
        )
        self.assertIsNone(compare(base, other.replace("client", "server")))


class Workspace:
    setUp = quality.Integration.setUp
    upload = quality.Integration.upload
    skills = rules.SKILLS

    def configure(self, grant=True, skills=None):
        quality.Integration.configure(
            self,
            grant,
            skills
            or ["requirement_review", "requirement_extract", *quality.rules.SKILLS, *self.skills],
        )

    def post(self, path, data, code=200, headers=ALICE, key=None):
        res = self.client.post(
            ROOT + path, headers={**headers, "Idempotency-Key": key or str(uuid4())}, json=data
        )
        self.assertEqual(res.status_code, code, res.text)
        return res.json

    def profile(self, **kwargs):
        app.config["AI_AGENT_ADMINS"] = "alice"
        res = self.client.put(
            ROOT + "/profile",
            headers={**ALICE, "Idempotency-Key": str(uuid4())},
            json={"expected_revision": 0, "policy": quality.uploads.policy(**kwargs)},
        )
        self.assertEqual(res.status_code, 200, res.text)
        self.addCleanup(quality.uploads.Integration.clear_profile, self, res.json["profile_id"])

    def seed(self, lines, revision=0):
        src = self.upload("selected.txt", "\n".join(lines).encode(), profile_revision=str(revision))
        self.source = f"/sources/{src['source_id']}"
        ext = self.post(
            self.source + "/extract", {"source_revision": 1, "profile_revision": revision}
        )
        return [{"requirement_id": b["requirement_ids"][0], "revision": 1} for b in ext["blocks"]]


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh")
class Integration(Workspace, unittest.TestCase):
    def test_scope_replay_graph_and_withdrawal(self):
        self.profile(mandatory_fields=["actor", "outcome", "audit"])
        pins = self.seed(
            [
                "The client shall respond within 1 second.",
                "The client shall respond over 1500 ms.",
                "The server shall log requests.",
            ],
            1,
        )
        ids = [p["requirement_id"] for p in pins]
        edges = [
            {"source": a, "target": b, "relation": "requires", "rationale": "Startup order"}
            for a, b in zip(ids, ids[1:] + ids[:1])
        ]
        data = {"profile_revision": 1, "members": pins, "edges": edges}
        key = str(uuid4())
        result = self.post("/conflicts", data, key=key)
        self.assertEqual(result, self.post("/conflicts", data, key=key))
        self.assertEqual(len(result["confirmed"]), 1)
        self.assertEqual(len(result["cycles"][0]), 4)
        self.assertEqual(result["topics"][0]["status"], "absent_from_selection")
        partial = dict(data, comparison_limit=1, traversal_limit=1)
        self.post("/conflicts", partial, 409, key=key)
        limited = self.post("/conflicts", partial)
        self.assertEqual(limited["gaps"], ["comparison_limit", "traversal_limit"])
        self.assertEqual(limited["topics"][0]["status"], "unknown")
        path = ROOT + "/conflicts/" + result["record_id"]
        for url, who in [(path, BOB), (path.replace("/cfw/", "/fleat/"), ALICE)]:
            res = self.client.get(url, headers=who)
            self.assertIn(res.status_code, [403, 404])
            self.assertNotIn(ids[0], res.text)
        self.post("/conflicts", dict(data, members=[dict(pins[0], revision=2)], edges=[]), 409)
        self.configure(skills=["requirement_review", "requirement_extract"])
        self.assertEqual(self.client.get(path, headers=ALICE).status_code, 403)
        self.configure()
        self.assertEqual(self.client.delete(ROOT + self.source, headers=ALICE).status_code, 204)
        self.assertEqual(self.client.get(path, headers=ALICE).status_code, 404)

    def test_upgrade(self):
        self.seed(["The client shall save drafts."])
        schema = "req_" + uuid4().hex
        with connect(app.config["AI_DATABASE"]) as db, db.transaction(force_rollback=True):
            db.execute(f"CREATE SCHEMA {schema}")
            db.execute(f"SET LOCAL search_path={schema},public")
            db.execute("CREATE TABLE ai_req_versions (LIKE public.ai_req_versions INCLUDING ALL)")
            db.execute("INSERT INTO ai_req_versions SELECT * FROM public.ai_req_versions")
            with db.transaction(force_rollback=True):
                db.execute(
                    Path(
                        "services/ai_agent/storage/migrations/048_requirement_records.sql"
                    ).read_text()
                )
            self.assertIsNone(
                db.execute("SELECT to_regclass(%s) AS t", (schema + ".ai_req_records",)).fetchone()[
                    "t"
                ]
            )
            self.assertTrue(db.execute("SELECT * FROM ai_req_versions").fetchone())
