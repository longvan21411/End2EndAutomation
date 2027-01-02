"""Separate processes for the isolated research-recovery runner."""

import hashlib
import os
import unittest
from pathlib import Path
from uuid import uuid4

from app import app
from services.ai_agent.agents.registry import CORE, Assistant
from services.ai_agent.storage import (
    agent_versions,
    chat,
    database,
    kb_coverage,
    kb_jobs,
    kb_policy,
    kb_website,
    management,
    website_crawl,
)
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

            if os.getenv("KB_RECOVERY_BASE") == "060":
                return
            for path in migrations[60:68]:
                db.execute(path.read_text())
                db.execute("INSERT INTO ai_migrations(version) VALUES (%s)", (path.name,))
            website_crawl.create(
                db,
                chat.principal(db, "alice"),
                "one",
                test_research_urls.ROOT + "one",
                roots=test_research_urls.ROOT,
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
            if os.getenv("KB_RECOVERY_BASE") == "060":
                website_crawl.create(
                    db, owner, "one", test_research_urls.ROOT + "one", roots=test_research_urls.ROOT
                )
            self.assertEqual(
                [r["name"] for r in website_crawl.listing(db, owner, None, 10)], ["one"]
            )
            source = website_crawl.create(
                db, owner, "two", test_research_urls.ROOT + "two", roots=test_research_urls.ROOT
            )
        website_crawl_id = source["id"]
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
        path = BASE + "/website-crawl/sources/" + str(website_crawl_id)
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

        # Freeze a scheduled occurrence between dispatch and the first worker claim.
        with database.connect(app.config["AI_DATABASE"]) as db, app.app_context():
            config = {**app.config, "AI_KB_WEBSITE": "1", "AI_KB_SYNC_INTERVALS": "60"}
            root = test_research_urls.ROOT
            scope = website_crawl.scope(owner, website_crawl.get(db, owner, website_crawl_id))
            self.fetch.side_effect = None
            job = kb_website.discover(
                db,
                scope,
                kb_website.Discover(expected_revision=1, authorize=True, directory=root),
                "restore-website",
                config,
            )
            self.assertTrue(kb_jobs.run_one(config))
            kb_coverage.configure(
                db,
                owner,
                website_crawl_id,
                kb_coverage.Schedule(
                    inventory_id=job, generation=0, enabled=True, interval_minutes=60
                ),
                config,
            )
            db.execute(
                "UPDATE ai_kb_website_sync SET next_due=now() WHERE source_id=%s",
                (website_crawl_id,),
            )
            self.assertTrue(kb_coverage.dispatch(db, config, {"alice"}))
            kb_policy.change(
                db,
                owner,
                False,
                {**config, "AI_KB_POLICY": "managed"},
                kb_policy.Proposal(kind="directory", url=root + "pending/", reason="restore"),
                uuid4().hex,
            )
            self.manifest(db, seed=True)

    def manifest(self, db, *, seed):
        # Compare only a digest outside the isolated projects.
        digest = hashlib.sha256()
        for table in (
            "ai_documents",
            "ai_chunks",
            "ai_kb_url_pages",
            "ai_kb_revisions",
            "ai_kb_url_jobs",
            "ai_kb_url_job_events",
            "ai_kb_inventory",
            "ai_kb_website_sync",
            "ai_research_sync",
            "ai_kb_rules",
            "ai_kb_rule_events",
            "ai_kb_policy_generation",
            "ai_research_members",
            "ai_research_assignments",
        ):
            rows = db.execute(
                f"SELECT to_jsonb(t)::text AS item FROM {table} t ORDER BY 1"
            ).fetchall()
            for row in rows:
                digest.update((table + " " + row["item"] + "\n").encode())
        path = Path(os.environ["KB_RECOVERY_MANIFEST"])
        if seed:
            path.write_text(digest.hexdigest())
        else:
            self.assertEqual(path.read_text(), digest.hexdigest())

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
            self.manifest(db, seed=False)
            config = {**app.config, "AI_KB_WEBSITE": "1", "AI_KB_SYNC_INTERVALS": "60"}
            self.fetch.return_value = b"<h1>Quartz compass calibration guide</h1>"
            with app.app_context():
                self.assertFalse(kb_coverage.dispatch(db, config, {"alice"}))
                self.assertTrue(kb_jobs.run_one(config))
                self.assertFalse(kb_jobs.run_one(config))
            self.fetch.assert_called_once_with(test_research_urls.ROOT + "two", "html")
            self.assertEqual(
                db.execute("""SELECT stage FROM ai_kb_url_jobs
                WHERE occurrence IS NOT NULL""").fetchone()["stage"],
                "ready",
            )
            rows = website_crawl.listing(db, owner, None, 10)
            self.assertCountEqual([r["name"] for r in rows], ["one", "two"])
            self.assertEqual(
                website_crawl.change(
                    db, owner, rows[0]["id"], 1, name="edited", roots=test_research_urls.ROOT
                )["revision"],
                2,
            )
            self.assertEqual(website_crawl.get(db, owner, rows[1]["id"]), rows[1])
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

        # An old reader carrying environment roots must fail closed after revocation.

        with database.connect(app.config["AI_DATABASE"]) as db:
            reviewer = chat.principal(db, "bob")
            config = {
                **app.config,
                "AI_KB_POLICY": "managed",
                "AI_RESEARCH_URL_ROOTS": test_research_urls.ROOT,
            }
            proposal = kb_policy.Proposal(
                kind="directory", url=test_research_urls.ROOT, reason="restore"
            )
            rule = kb_policy.change(db, owner, False, config, proposal, uuid4().hex)["id"]
            for rev, action in enumerate(("approve", "disable"), 1):
                kb_policy.change(
                    db,
                    reviewer,
                    True,
                    config,
                    kb_policy.Decision(action=action, expected_revision=rev, reason="test"),
                    uuid4().hex,
                    rule,
                )
                self.assertEqual(bool(kb_policy.compare(db, config)["unchanged"]), rev == 1)
            db.execute("SELECT set_config('ai.url_roots',%s,false)", (test_research_urls.ROOT,))
            self.assertFalse(
                db.execute("SELECT ai_kb_visible(%s) AS ok", (managed["document_id"],)).fetchone()[
                    "ok"
                ]
            )
