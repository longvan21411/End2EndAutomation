"""Separate processes for the isolated research-recovery runner."""

import os
import unittest
from pathlib import Path

from app import app
from services.ai_agent.agents.registry import CORE, Assistant
from services.ai_agent.storage import agent_versions, database, management
from tests import test_research_urls
from tests.test_ai_agent import BASE
from tests.test_ai_chat import ALICE, BOB


@unittest.skipUnless(os.getenv("RUN_RESEARCH_RECOVERY") == "1", "use research-recovery")
class Recovery(unittest.TestCase):
    setUp = test_research_urls.Imports.setUp
    preview = test_research_urls.Imports.preview
    confirm = test_research_urls.Imports.confirm
    root = BASE + "/research/collections"
    profile = Assistant(
        id="legacy_trial",
        name="Legacy",
        instructions="Read guides.",
        skills={**CORE, "research": ["knowledge"]},
    )

    def test_legacy(self):
        migrations = sorted(Path(database.__file__).with_name("migrations").glob("*.sql"))
        with database.connect(app.config["AI_DATABASE"]) as db, db.transaction():
            db.execute("""CREATE TABLE ai_migrations (
                version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())""")
            for path in migrations[:17]:
                db.execute(path.read_text())
                db.execute("INSERT INTO ai_migrations(version) VALUES (%s)", (path.name,))
            version = agent_versions.record(db, self.profile)
            db.execute(
                """WITH legacy AS (
                INSERT INTO ai_principals(subject) VALUES ('alice') RETURNING owner_id
            ) INSERT INTO ai_user_agents(agent_id,version,enabled,updated_by)
            SELECT %s,%s,true,owner_id FROM legacy""",
                (self.profile.id, version),
            )

    def test_seed(self):
        app.config.update(AI_AGENT_ADMINS="alice", AI_USER_AGENTS="")
        doc = self.confirm(self.preview()).json
        row = self.client.post(self.root, headers=ALICE, json={"name": "Recovery"}).json
        data = {
            "name": row["name"],
            "revision": 1,
            "archived": False,
            "members": [{"document_id": doc["document_id"], "revision": 1}],
            "assignments": {self.profile.id: self.profile.configuration_version},
        }
        result = self.client.put(self.root + "/" + row["collection_id"], headers=ALICE, json=data)
        self.assertEqual(result.status_code, 200, result.text)

    def test_restore(self):
        app.config.update(AI_AGENT_ADMINS="alice", AI_USER_AGENTS="")
        with database.connect(app.config["AI_DATABASE"]) as db:
            self.assertEqual(management.directory(db, "")[self.profile.id][0], self.profile)
            versions = [r["version"] for r in db.execute("SELECT version FROM ai_migrations")]
            paths = Path(database.__file__).with_name("migrations").glob("*.sql")
            self.assertCountEqual(versions, [p.name for p in paths])
        (row,) = self.client.get(self.root, headers=ALICE).json["items"]
        self.assertEqual(row["assignments"], {self.profile.id: self.profile.configuration_version})
        did = row["members"][0]["document_id"]
        path = self.root + "/" + row["collection_id"] + "/search"
        query = {"query": "Orchid public guide", "revision": 2}
        self.assertEqual(self.client.post(path, headers=BOB, json=query).status_code, 404)
        (hit,) = self.client.post(path, headers=ALICE, json=query).json["matches"]
        self.assertIsNotNone(hit["distance"])
        self.assertEqual(hit["citation"]["document_id"], did)
        doc = BASE + "/documents/" + did
        (restored,) = self.client.get(BASE + "/documents", headers=ALICE).json["items"]
        self.assertEqual(restored["document_id"], did)
        self.assertFalse(restored["sync"]["auto_update"])
        self.assertEqual(self.client.post(doc + "/reindex", headers=ALICE).json["revision"], 2)
        self.assertEqual(self.client.post(path, headers=ALICE, json=query).json["matches"], [])
