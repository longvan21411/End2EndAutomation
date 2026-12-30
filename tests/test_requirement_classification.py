"""Requirement classification, normalization and override provenance checks."""

import json
import os
import unittest
from pathlib import Path
from uuid import uuid4

from pydantic import ValidationError

from app import app
from services.ai_agent.agents import requirement_classification as rules
from services.ai_agent.agents import requirement_extraction as extraction
from services.ai_agent.storage.database import connect
from tests import test_requirement_sources as uploads
from tests.test_ai_chat import ALICE, BOB

ROOT = uploads.ROOT.removesuffix("/sources")


class Classification(unittest.TestCase):
    def test_mixed_classification_and_unknown(self):
        mixed = rules.classify(
            "When the user submits a search, the system shall return matching results "
            "in at most 500 ms."
        )
        self.assertEqual(mixed["levels"], ["stakeholder", "system"])
        self.assertEqual(mixed["attributes"], ["performance", "functional"])
        self.assertEqual(mixed["rule_version"], rules.VERSION)

        ambiguous = rules.classify("It shall handle items.")
        self.assertEqual(ambiguous["levels"], ["unknown"])
        self.assertEqual(ambiguous["attributes"], ["unknown"])
        self.assertEqual(ambiguous["flags"], ["ambiguous_level"])

    def test_normalization_operators_and_units(self):
        lt_clause = "The system shall respond in less than 2 seconds."
        le_clause = "The system shall respond in at most 2000 ms."
        lt_norm = rules.normalize(lt_clause)
        le_norm = rules.normalize(le_clause)
        self.assertEqual(lt_norm["wording"], lt_clause)
        self.assertEqual(lt_norm["constraints"][0]["operator"], "lt")
        self.assertEqual(lt_norm["constraints"][0]["normalized_value"], 2000)
        self.assertEqual(lt_norm["constraints"][0]["normalized_unit"], "ms")
        self.assertEqual(le_norm["constraints"][0]["operator"], "le")
        self.assertEqual(le_norm["constraints"][0]["normalized_value"], 2000)
        self.assertEqual(le_norm["constraints"][0]["normalized_unit"], "ms")

        size_norm = rules.normalize(
            "The payload shall be at least 512 KiB and availability >= 99.5 %."
        )
        self.assertEqual(
            [
                (c["operator"], c["normalized_value"], c["normalized_unit"])
                for c in size_norm["constraints"]
            ],
            [("ge", 524288, "bytes"), ("ge", 99.5, "%")],
        )

    def test_unsupported_units_and_conflicting_labels(self):
        unsupported = rules.normalize("The system shall finish in less than 5 parsecs.")
        self.assertEqual(unsupported["flags"], ["unsupported_unit"])
        self.assertEqual(unsupported["constraints"][0]["status"], "unsupported_unit")
        self.assertIsNone(unsupported["constraints"][0]["normalized_value"])

        with self.assertRaises(ValidationError):
            rules.OverrideRequest(
                expected_revision=1,
                attributes=["unknown", "functional"],
                reason="Conflicting labels",
            )
        with self.assertRaises(ValidationError):
            rules.OverrideRequest(
                expected_revision=1,
                levels=["business", "business"],
                reason="Duplicate labels",
            )


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh")
class Integration(unittest.TestCase):
    setUp = uploads.Integration.setUp
    upload = uploads.Integration.upload

    def configure(self, grant=True, skills=None):
        uploads.Integration.configure(self, grant=grant)
        if not grant:
            return
        if skills is None:
            skills = [
                "requirement_review",
                extraction.SKILL,
                *rules.SKILLS,
            ]
        profiles = json.loads(app.config["AI_USER_AGENTS"])
        for profile in profiles:
            profile["skills"]["requirement"] = list(skills)
        app.config["AI_USER_AGENTS"] = json.dumps(profiles)

    def _seed_draft(self):
        res = self.upload(
            "spec.txt",
            b"When the user submits a search, the system shall respond in less than 2 seconds.",
        )
        sid = res["source_id"]
        ext = self.client.post(
            f"{ROOT}/sources/{sid}/extract",
            headers={**ALICE, "Idempotency-Key": f"ext-{uuid4()}"},
            json={"source_revision": 1, "profile_revision": 0, "limit": 25},
        )
        self.assertEqual(ext.status_code, 200, ext.text)
        return ext.json["blocks"][0]["requirement_ids"][0]

    def test_classify_normalize_override_and_isolation(self):
        rid = self._seed_draft()

        c_key = f"cls-{uuid4()}"
        c_res = self.client.post(
            f"{ROOT}/drafts/{rid}/classify",
            headers={**ALICE, "Idempotency-Key": c_key},
            json={"profile_revision": 0},
        )
        self.assertEqual(c_res.status_code, 200, c_res.text)
        self.assertEqual([x["label"] for x in c_res.json["levels"]], ["stakeholder", "system"])
        self.assertEqual(
            [x["label"] for x in c_res.json["attributes"]], ["functional", "performance"]
        )

        # Idempotent retry returns 200; mismatched payload with same key returns 409
        retry = self.client.post(
            f"{ROOT}/drafts/{rid}/classify",
            headers={**ALICE, "Idempotency-Key": c_key},
            json={"profile_revision": 0},
        )
        self.assertEqual(retry.status_code, 200)
        conflict = self.client.post(
            f"{ROOT}/drafts/{rid}/classify",
            headers={**ALICE, "Idempotency-Key": c_key},
            json={"profile_revision": 1},
        )
        self.assertEqual(conflict.status_code, 409)

        n_res = self.client.post(
            f"{ROOT}/drafts/{rid}/normalize",
            headers={**ALICE, "Idempotency-Key": f"norm-{uuid4()}"},
            json={"profile_revision": 0},
        )
        self.assertEqual(n_res.status_code, 200, n_res.text)
        self.assertEqual(n_res.json["normalization"]["constraints"][0]["operator"], "lt")
        self.assertEqual(n_res.json["normalization"]["constraints"][0]["normalized_value"], 2000)

        # Manual override with provenance
        ov_res = self.client.put(
            f"{ROOT}/drafts/{rid}/classification",
            headers={**ALICE, "Idempotency-Key": f"ov-{uuid4()}"},
            json={
                "expected_revision": 1,
                "profile_revision": 0,
                "levels": ["software"],
                "reason": "Scoped to search handler",
            },
        )
        self.assertEqual(ov_res.status_code, 200, ov_res.text)
        self.assertEqual(ov_res.json["levels"][0]["label"], "software")
        self.assertEqual(ov_res.json["levels"][0]["method"], "manual")
        self.assertEqual(ov_res.json["levels"][0]["override_reason"], "Scoped to search handler")

        # Rerunning classify on the same revision preserves the manual override
        rerun = self.client.post(
            f"{ROOT}/drafts/{rid}/classify",
            headers={**ALICE, "Idempotency-Key": f"re-{uuid4()}"},
            json={"profile_revision": 0},
        )
        self.assertEqual(rerun.status_code, 200)
        self.assertEqual([x["label"] for x in rerun.json["levels"]], ["software"])
        self.assertEqual(rerun.json["levels"][0]["method"], "manual")

        # Stale revision override returns 409; cross-account returns 404
        stale = self.client.put(
            f"{ROOT}/drafts/{rid}/classification",
            headers={**ALICE, "Idempotency-Key": f"stale-{uuid4()}"},
            json={
                "expected_revision": 2,
                "profile_revision": 0,
                "levels": ["system"],
                "reason": "No",
            },
        )
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(
            self.client.get(f"{ROOT}/drafts/{rid}/classification", headers=BOB).status_code, 404
        )

        # Missing skill returns 403
        self.configure(skills=["requirement_review", extraction.SKILL])
        self.assertEqual(
            self.client.post(
                f"{ROOT}/drafts/{rid}/classify",
                headers={**ALICE, "Idempotency-Key": f"deny-{uuid4()}"},
                json={"profile_revision": 0},
            ).status_code,
            403,
        )

    def test_upgrade_rollback(self):
        self._seed_draft()
        migration = Path("services/ai_agent/storage/migrations/046_requirement_classification.sql")
        schema = f"req_cls_{uuid4().hex[:8]}"
        with connect(app.config["AI_DATABASE"]) as db, db.transaction(force_rollback=True):
            db.execute(f"CREATE SCHEMA {schema}")
            db.execute(f"SET LOCAL search_path={schema},public")
            for table in ("ai_req_requirements", "ai_req_versions"):
                db.execute(f"CREATE TABLE {table} (LIKE public.{table} INCLUDING ALL)")
                db.execute(f"INSERT INTO {table} SELECT * FROM public.{table}")
            with db.transaction(force_rollback=True):
                db.execute(migration.read_text(encoding="utf-8"))
                self.assertFalse(db.execute("SELECT * FROM ai_req_categories").fetchall())
            self.assertIsNone(
                db.execute(
                    "SELECT to_regclass(%s) AS t", (f"{schema}.ai_req_categories",)
                ).fetchone()["t"]
            )
