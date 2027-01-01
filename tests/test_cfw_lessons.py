import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from app import app
from services.ai_agent.agents import project_lessons as lessons
from services.ai_agent.rag.ingest import Options
from services.ai_agent.storage import documents
from services.ai_agent.storage.database import connect
from tests.test_ai_chat import ALICE, BASE, BOB
from tests.test_cfw_incidents import GRANTS, incident
from tests.test_cfw_policy import Fixture

ACTIONS = [*GRANTS, "lessons.read", "lessons.propose", "lessons.review", "lessons.withdraw"]
APPROVE = {"intent": "approve", "expected_version": 1, "rationale": "Confirmed against outage"}
WITHDRAW = {"intent": "withdraw", "expected_version": 2, "rationale": "Replaced check"}


def shared(data, name, readers):
    app.config["AI_RAG"] = {**app.config["AI_RAG"], "readers": readers}
    with connect(app.config["AI_DATABASE"]) as db:
        row, _ = documents.index(
            db, Options.model_validate(app.config["AI_RAG"]), None, name, json.dumps(data).encode()
        )
    return row["document_id"]


class Validation(unittest.TestCase):
    def test_summary(self):
        for text in ["", "<script>", "password=test", "Bearer abc", "foo@example.org"]:
            with self.assertRaises(ValueError):
                lessons.clean(text)
        self.assertEqual(lessons.clean(" Check retries. "), "Check retries.")


class Setup(Fixture):
    def setup_lesson(self):
        did = shared(incident(), "outage.md", ["alice", "bob"])
        self.configure([did])
        self.activate(ACTIONS)
        self.reviewed(
            "sources",
            {
                "document_id": str(did),
                "document_revision": 1,
                "expected_revision": 0,
                "category": "incident",
                "authority": "Fixture",
                "audience": "repository",
                "expires_at": "2099-01-01T00:00:00Z",
            },
        )
        self.body = {
            "intent": "propose",
            "pins": [{"document_id": str(did), "binding_revision": 1}],
            "applicability": "api",
            "summary": "Compare retry counts.",
            "expires_at": "2090-01-01T00:00:00Z",
        }
        self.path = "lessons/proposals"

    def items(self, actor=ALICE, path="lessons", **args):
        response = self.client.get(
            self.base + path,
            query_string=dict(configuration_version=self.version, **args),
            headers=actor,
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json["result"]["items"]

    def propose(self):
        lid = self.call(self.path, self.body, status=201)["id"]
        return f"lessons/{lid}/decision"


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "disposable incident")
class Lifecycle(Setup, unittest.TestCase):
    def test_replacement(self):
        self.setup_lesson()
        self.call(self.propose(), APPROVE, BOB)
        self.body.update(supersedes=self.items()[0]["id"], summary="Compare retry intervals.")
        replacement = self.propose()
        with patch.object(lessons.store, "record", side_effect=lessons.Conflict):
            self.call(replacement, APPROVE, BOB, status=409)
        self.assertEqual(self.items()[0]["summary"], "Compare retry counts.")
        self.call(replacement, APPROVE, BOB)
        self.assertEqual([item["summary"] for item in self.items()], [self.body["summary"]])

    def test_expiry_and_isolation(self):
        self.setup_lesson()
        with connect(app.config["AI_DATABASE"]) as db:
            memory = "SELECT * FROM ai_memory_entries ORDER BY vector_id"
            before = db.execute(memory).fetchall()
            self.call(self.propose(), APPROVE, BOB)
            self.body["summary"] = "Avoid retry comparisons."
            self.call(self.propose(), APPROVE, BOB)
            items = self.items()
            self.assertEqual(len(items), 2)
            self.assertEqual(items[0]["pin"]["observations"], ["failure", "healthy"])
            db.execute(
                """UPDATE ai_project_lessons SET
                effective_at=now()-interval '2 days',expires_at=now()-interval '1 day'
                WHERE project=%s""",
                (self.project,),
            )
            self.assertFalse(self.items())
            self.assertEqual(before, db.execute(memory).fetchall())
            self.assertFalse(
                db.execute(
                    "SELECT 1 FROM ai_project_lessons WHERE project IN ('general','fleat')"
                ).fetchall()
            )

    def test_upgrade_and_rollback(self):
        migration = Path("services/ai_agent/storage/migrations/054_project_lessons.sql")
        with connect(app.config["AI_DATABASE"]) as db, db.transaction(force_rollback=True):
            db.execute("CREATE SCHEMA lesson_upgrade")
            db.execute("SET LOCAL search_path TO lesson_upgrade, public")
            db.execute("CREATE TABLE ai_principals(owner_id uuid PRIMARY KEY)")
            db.execute("INSERT INTO ai_principals VALUES (%s)", (uuid4(),))
            with db.transaction(force_rollback=True):
                db.execute(migration.read_text())
                db.execute("SELECT * FROM lesson_upgrade.ai_project_lessons")
            self.assertIsNone(
                db.execute(
                    "SELECT to_regclass('lesson_upgrade.ai_project_lessons') AS name"
                ).fetchone()["name"]
            )
            self.assertEqual(len(db.execute("SELECT * FROM ai_principals").fetchall()), 1)

    def test_review(self):
        self.setup_lesson()
        for changes in [
            {"applicability": "API"},
            {"expires_at": "2000-01-01T00:00:00Z"},
            {"pins": [{**self.body["pins"][0], "binding_revision": 2}]},
        ]:
            self.call(self.path, {**self.body, **changes}, status=409)
        path = self.propose()
        self.assertFalse(self.items())
        self.assertEqual(len(self.items(BOB, "lessons/queue")), 1)
        self.call(path, APPROVE, status=403)
        with patch.object(lessons.store, "record", side_effect=lessons.Conflict):
            self.call(path, APPROVE, BOB, status=409)
        self.assertFalse(self.items())
        key = uuid4().hex
        receipt = self.call(path, APPROVE, BOB, key=key)
        self.assertEqual(self.call(path, APPROVE, BOB, key=key), receipt)
        self.call(path, {**APPROVE, "rationale": "Changed"}, BOB, key=key, status=409)
        self.assertEqual(len(self.items()), 1)
        self.assertFalse(self.items(applicability="API"))
        self.call(path, WITHDRAW, BOB, status=403)
        self.call(path, {**WITHDRAW, "expected_version": 1}, status=409)
        with patch.dict(app.config["AI_RAG"], readers=["alice"]):
            self.assertFalse(self.items(BOB))
            self.call(path, APPROVE, BOB, key=key, status=403)
        original = lessons.collect

        def revoke(*args):
            items = original(*args)
            app.config["AI_RAG"]["readers"] = []
            return items

        with patch.dict(app.config["AI_RAG"]), patch.object(lessons, "collect", revoke):
            res = self.client.get(
                self.base + "lessons",
                query_string={"configuration_version": self.version},
                headers=ALICE,
            )
            self.assertEqual(res.status_code, 403)
            self.assertNotIn("retry counts", res.text)
        self.call(path, WITHDRAW)
        self.assertFalse(self.items())
        self.assertEqual(len(self.items(path="lessons/history")[0]["history"]), 3)
        self.call(path, APPROVE, BOB, key=key, status=409)
        self.call(self.propose(), {**APPROVE, "intent": "reject"}, BOB)
        self.assertFalse(self.items())
        self.base = BASE + "/agents/fleat/expert/"
        self.configure([])
        self.call(path, APPROVE, BOB, status=409)


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "disposable restart")
class Persistence(Setup, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.project = "lesson_restart"
        self.base = BASE + "/agents/lesson_restart/expert/"

    def test_before_restart(self):
        self.setup_lesson()
        self.call(self.propose(), APPROVE, BOB)
        self.assertEqual(len(self.items()), 1)

    def test_after_restart(self):
        with connect(app.config["AI_DATABASE"]) as db:
            did = db.execute(
                "SELECT document_id FROM ai_project_sources WHERE project=%s", (self.project,)
            ).fetchone()["document_id"]
        self.configure([did])
        item = self.items()[0]
        self.call("lessons/" + item["id"] + "/decision", WITHDRAW)
        self.assertFalse(self.items())
        with connect(app.config["AI_DATABASE"]) as db:
            self.assertTrue(
                documents.remove(db, Options.model_validate(app.config["AI_RAG"]), None, did)
            )
