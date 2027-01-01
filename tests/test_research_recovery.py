"""Separate processes for the isolated research-recovery runner."""

import os
import unittest
from pathlib import Path

from app import app
from services.ai_agent.agents.registry import CORE, Assistant
from services.ai_agent.storage import agent_versions, chat, database, kb_jobs, kb_url, management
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

            # Upgrade a populated pre-source schema, including an owner preview.
            for path in migrations[17:60]:
                db.execute(path.read_text())
                db.execute("INSERT INTO ai_migrations(version) VALUES (%s)", (path.name,))
            db.execute(
                """INSERT INTO ai_research_url_previews
                (owner_id,source,checksum,revision,expires_at)
                SELECT owner_id,'https://docs.example.org/manual/','test',0,now()
                FROM ai_principals WHERE subject='alice'"""
            )

    def test_seed(self):
        with database.connect(app.config["AI_DATABASE"]) as db:
            owner = chat.principal(db, "alice")
            self.assertEqual(
                db.execute(
                    "SELECT checksum FROM ai_research_url_previews WHERE owner_id=%s", (owner,)
                ).fetchone()["checksum"],
                "test",
            )
            for label in ("one", "two"):
                source = kb_url.create(
                    db, owner, label, test_research_urls.ROOT + label, roots=test_research_urls.ROOT
                )
        kb_url_id = source["id"]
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

        self.fetch.return_value = b"<h1>Quartz compass calibration guide</h1>"
        path = BASE + "/kb-url/sources/" + str(kb_url_id)
        preview = self.client.post(path + "/preview", headers=ALICE, json={"expected_revision": 1})
        doc = self.client.post(
            path + "/import",
            headers={**ALICE, "Idempotency-Key": "recovery"},
            json={"expected_revision": 1, "preview_id": preview.json["preview_id"]},
        )
        self.assertEqual(doc.status_code, 202, doc.text)
        with app.app_context():
            self.assertTrue(kb_jobs.run_one(app.config))
        doc = self.client.get(doc.json["status_url"], headers=ALICE)
        self.assertEqual(doc.json["state"], "succeeded", doc.text)
        self.check_manifest(doc.json["document_id"])
        data.update(revision=2, members=[{"document_id": doc.json["document_id"], "revision": 1}])
        result = self.client.put(self.root + "/" + row["collection_id"], headers=ALICE, json=data)
        self.assertEqual(result.status_code, 200, result.text)
        self.check_assigned(doc.json["document_id"])

    def check_assigned(self, did):
        from langchain_core.messages import AIMessage

        from tests.test_ai_chat import USAGE

        self.fetch.reset_mock()
        self.fetch.side_effect = AssertionError("Unexpected publisher access")
        self.factory.return_value.invoke.return_value = AIMessage(
            content="Quartz compass calibration guide [1].", usage_metadata=USAGE
        )
        session = self.client.post(
            BASE + "/sessions", headers=ALICE, json={"agent_id": self.profile.id}
        )
        reply = self.client.post(
            BASE + "/chat",
            headers=ALICE,
            json={
                "session_id": session.json["session_id"],
                "message": "Quartz compass calibration guide",
                "use_documents": True,
            },
        )
        self.assertEqual(reply.status_code, 200, reply.text)
        ref = reply.json["citations"][0]
        self.assertEqual(
            (ref["document_id"], ref["revision"], ref["source"]),
            (did, 1, test_research_urls.ROOT + "two"),
        )
        self.fetch.assert_not_called()

    def check_manifest(self, did):
        from services.ai_agent.rag import ingest
        from services.ai_agent.storage import documents

        with database.connect(app.config["AI_DATABASE"]) as db:
            doc = documents.owned_document(db, chat.principal(db, "alice"), did)
            self.assertEqual(doc["revision"], 1)
            self.assertEqual(doc["chunk_count"], 1)
            self.assertEqual(
                doc["content_hash"], ingest.digest(b"<h1>Quartz compass calibration guide</h1>")
            )
            self.assertTrue(
                documents.intact(db, ingest.Options.model_validate(app.config["AI_RAG"]), doc)
            )

    def test_restore(self):
        app.config.update(AI_AGENT_ADMINS="alice", AI_USER_AGENTS="")
        with database.connect(app.config["AI_DATABASE"]) as db:
            owner = chat.principal(db, "alice")
            rows = kb_url.listing(db, owner, None, 10)
            self.assertCountEqual([r["name"] for r in rows], ["one", "two"])
            self.assertEqual(
                kb_url.change(
                    db, owner, rows[0]["id"], 1, name="edited", roots=test_research_urls.ROOT
                )["revision"],
                2,
            )
            self.assertEqual(kb_url.get(db, owner, rows[1]["id"]), rows[1])
            self.assertEqual(management.directory(db, "")[self.profile.id][0], self.profile)
            versions = [r["version"] for r in db.execute("SELECT version FROM ai_migrations")]
            paths = Path(database.__file__).with_name("migrations").glob("*.sql")
            self.assertCountEqual(versions, [p.name for p in paths])
        (row,) = self.client.get(self.root, headers=ALICE).json["items"]
        self.assertEqual(row["assignments"], {self.profile.id: self.profile.configuration_version})
        self.check_assigned(row["members"][0]["document_id"])
        docs = self.client.get(BASE + "/documents", headers=ALICE).json["items"]
        did = next(
            d["document_id"] for d in docs if d["document_id"] != row["members"][0]["document_id"]
        )
        result = self.client.put(
            self.root + "/" + row["collection_id"],
            headers=ALICE,
            json={
                "name": row["name"],
                "revision": 3,
                "archived": False,
                "members": [{"document_id": did, "revision": 1}],
                "assignments": row["assignments"],
            },
        )
        self.assertEqual(result.status_code, 200, result.text)
        path = self.root + "/" + row["collection_id"] + "/search"
        query = {"query": "Orchid public guide", "revision": 4}
        self.assertEqual(self.client.post(path, headers=BOB, json=query).status_code, 404)
        (hit,) = self.client.post(path, headers=ALICE, json=query).json["matches"]
        self.assertIsNotNone(hit["distance"])
        self.assertEqual(hit["citation"]["document_id"], did)
        doc = BASE + "/documents/" + did
        rows = self.client.get(BASE + "/documents", headers=ALICE).json["items"]
        self.assertEqual(len(rows), 2)
        restored = next(r for r in rows if r["document_id"] == did)
        managed = next(r for r in rows if r["document_id"] != did)
        self.check_manifest(managed["document_id"])
        self.fetch.side_effect = AssertionError("Unexpected publisher access")
        hits = self.client.post(
            BASE + "/search",
            headers=ALICE,
            json={"query": "Quartz compass calibration guide", "top_k": 1},
        ).json
        self.assertEqual(hits["matches"][0]["citation"]["document_id"], managed["document_id"])
        self.assertEqual(hits["matches"][0]["citation"]["source"], test_research_urls.ROOT + "two")
        self.fetch.assert_not_called()
        self.assertEqual(restored["document_id"], did)
        self.assertFalse(restored["sync"]["auto_update"])
        self.assertEqual(self.client.post(doc + "/reindex", headers=ALICE).json["revision"], 2)
        self.assertEqual(self.client.post(path, headers=ALICE, json=query).json["matches"], [])
