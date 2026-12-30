"""Requirement quality analysis, duplicate detection and dismissal provenance checks."""

import json
import os
import unittest
from pathlib import Path
from uuid import uuid4

from app import app
from services.ai_agent.agents import requirement_extraction as extraction
from services.ai_agent.agents import requirement_quality as rules
from services.ai_agent.storage.database import connect
from tests import test_requirement_sources as uploads
from tests.test_ai_chat import ALICE, BOB

ROOT = uploads.ROOT.removesuffix("/sources")


class Quality(unittest.TestCase):
    def test_defective_clauses_and_clean_controls(self):
        rid = str(uuid4())
        vague = rules.analyze_single(
            rid, 1, "The system shall respond quickly.", {rules.AMBIGUITY_SKILL}
        )
        self.assertEqual([f["rule_id"] for f in vague], ["vague_term"])
        self.assertEqual(vague[0]["span_text"], "quickly")

        clean_vague = rules.analyze_single(
            rid,
            1,
            "The system shall respond within 200 ms.",
            rules.SKILLS - {rules.DUPLICATE_SKILL},
        )
        self.assertEqual(clean_vague, [])

        missing_actor = rules.analyze_single(
            rid, 1, "Drafts shall be retained.", {rules.COMPLETENESS_SKILL}
        )
        self.assertEqual([f["rule_id"] for f in missing_actor], ["missing_actor"])
        self.assertEqual(missing_actor[0]["missing_field"], "actor")

        missing_cond = rules.analyze_single(
            rid, 1, "The client shall retry synchronization.", {rules.COMPLETENESS_SKILL}
        )
        self.assertEqual([f["rule_id"] for f in missing_cond], ["missing_condition"])

        unbounded = rules.analyze_single(
            rid, 1, "The system shall process within a short time.", {rules.COMPLETENESS_SKILL}
        )
        self.assertEqual([f["rule_id"] for f in unbounded], ["unbounded_threshold"])
        self.assertEqual(unbounded[0]["missing_field"], "threshold")

        untestable = rules.analyze_single(
            rid, 1, "The interface shall be easy to use.", {rules.TESTABILITY_SKILL}
        )
        self.assertEqual([f["rule_id"] for f in untestable], ["untestable_outcome"])

        for wording in (
            "The client shall retain drafts.",
            "After a network failure the client shall retry synchronization.",
            "The system shall process within 1 second.",
            "The interface shall show a confirmation message.",
        ):
            self.assertEqual(rules.analyze_single(rid, 1, wording, rules.SKILLS), [])
        for findings, text in (
            (vague, "The system shall respond quickly."),
            (missing_actor, "Drafts shall be retained."),
            (missing_cond, "The client shall retry synchronization."),
            (unbounded, "The system shall process within a short time."),
            (untestable, "The interface shall be easy to use."),
        ):
            issue = findings[0]
            self.assertTrue(issue["rationale"] and issue["suggested_fix"])
            if issue["span_text"]:
                start, end = issue["span_start"], issue["span_end"]
                self.assertEqual(text[start:end], issue["span_text"])
            else:
                self.assertIn(issue["missing_field"], {"actor", "condition"})
        self.assertIn("unknown", unbounded[0]["rationale"])

    def test_duplicates_and_threshold_distinction(self):
        base = {
            "requirement_id": uuid4(),
            "requirement_key": "REQ-000001",
            "revision": 1,
            "wording": "The client shall retain drafts within 500 ms.",
        }
        exact = {
            "requirement_id": uuid4(),
            "requirement_key": "REQ-000002",
            "revision": 1,
            "wording": "The client shall retain drafts within 500 ms.",
        }
        paraphrase = {
            "requirement_id": uuid4(),
            "requirement_key": "REQ-000003",
            "revision": 1,
            "wording": "The client shall keep drafts within 0.5 seconds.",
        }
        different_threshold = {
            "requirement_id": uuid4(),
            "requirement_key": "REQ-000004",
            "revision": 1,
            "wording": "The client shall retain drafts within 2000 ms.",
        }
        for variant in ("less than 500 ms", "within 500 ticks", "within 500 seconds"):
            peer = {**exact, "wording": base["wording"].replace("within 500 ms", variant)}
            self.assertEqual(rules.detect_duplicates(base, [peer]), [])
        findings = rules.detect_duplicates(base, [exact, paraphrase, different_threshold])
        self.assertEqual(
            [(f["rule_id"], f["related_requirement_id"]) for f in findings],
            [
                ("exact_duplicate", str(exact["requirement_id"])),
                ("paraphrase_duplicate", str(paraphrase["requirement_id"])),
            ],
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
            skills = ["requirement_review", extraction.SKILL, *rules.SKILLS]
        profiles = json.loads(app.config["AI_USER_AGENTS"])
        for profile in profiles:
            profile["skills"]["requirement"] = list(skills)
        app.config["AI_USER_AGENTS"] = json.dumps(profiles)

    def _seed_two_drafts(self):
        res = self.upload(
            "quality.txt",
            (
                b"The system shall respond quickly and be easy to use.\n"
                b"The system shall respond quickly and be easy to use.\n"
            ),
        )
        sid = res["source_id"]
        ext = self.client.post(
            f"{ROOT}/sources/{sid}/extract",
            headers={**ALICE, "Idempotency-Key": f"ext-{uuid4()}"},
            json={"source_revision": 1, "profile_revision": 0, "limit": 25},
        )
        self.assertEqual(ext.status_code, 200, ext.text)
        return ext.json["blocks"][0]["requirement_ids"][0], ext.json["blocks"][1][
            "requirement_ids"
        ][0]

    def test_repeat_checks_dismissal_reopen_and_isolation(self):
        rid1, rid2 = self._seed_two_drafts()

        # Run ambiguity + testability + duplicate checks
        q1 = self.client.post(
            f"{ROOT}/drafts/{rid1}/quality",
            headers={**ALICE, "Idempotency-Key": f"q1-{uuid4()}"},
            json={"profile_revision": 0},
        )
        self.assertEqual(q1.status_code, 200, q1.text)
        rule_ids = [f["rule_id"] for f in q1.json["findings"]]
        self.assertIn("vague_term", rule_ids)
        self.assertIn("untestable_outcome", rule_ids)
        self.assertIn("exact_duplicate", rule_ids)
        initial_count = len(q1.json["findings"])

        # Repeated check does not multiply findings or suppress unrelated issues
        q2 = self.client.post(
            f"{ROOT}/drafts/{rid1}/quality",
            headers={**ALICE, "Idempotency-Key": f"q2-{uuid4()}"},
            json={"profile_revision": 0, "checks": ["ambiguity_detection"]},
        )
        self.assertEqual(q2.status_code, 200, q2.text)
        self.assertEqual(len(q2.json["findings"]), initial_count)

        # Dismiss the duplicate finding with rationale
        dup = next(f for f in q2.json["findings"] if f["rule_id"] == "exact_duplicate")
        dis = self.client.post(
            f"{ROOT}/drafts/{rid1}/findings/{dup['finding_id']}/dismiss",
            headers={**ALICE, "Idempotency-Key": f"dis-{uuid4()}"},
            json={
                "expected_revision": 1,
                "profile_revision": 0,
                "expected_related_revision": 1,
                "reason": "Intentional split",
            },
        )
        self.assertEqual(dis.status_code, 200, dis.text)
        self.assertEqual(dis.json["state"], "dismissed")
        self.assertEqual(dis.json["dismissal_reason"], "Intentional split")

        # Re-running duplicate_detection with unchanged evidence keeps it dismissed
        q3 = self.client.post(
            f"{ROOT}/drafts/{rid1}/quality",
            headers={**ALICE, "Idempotency-Key": f"q3-{uuid4()}"},
            json={"profile_revision": 0, "checks": ["duplicate_detection"]},
        )
        self.assertEqual(q3.status_code, 200)
        dup_after = next(f for f in q3.json["findings"] if f["finding_id"] == dup["finding_id"])
        self.assertEqual(dup_after["state"], "dismissed")

        # Changing the peer wording changes the duplicate evidence and reopens the finding
        edit_peer = self.client.put(
            f"{ROOT}/drafts/{rid2}",
            headers={**ALICE, "Idempotency-Key": f"ed-{uuid4()}"},
            json={
                "expected_revision": 1,
                "profile_revision": 0,
                "wording": "The system shall reply quickly and be easy to use.",
            },
        )
        self.assertEqual(edit_peer.status_code, 200, edit_peer.text)
        q4 = self.client.post(
            f"{ROOT}/drafts/{rid1}/quality",
            headers={**ALICE, "Idempotency-Key": f"q4-{uuid4()}"},
            json={"profile_revision": 0, "checks": ["duplicate_detection"]},
        )
        self.assertEqual(q4.status_code, 200)
        para = next(f for f in q4.json["findings"] if f["rule_id"] == "paraphrase_duplicate")
        self.assertEqual(para["state"], "open")
        self.assertNotIn("exact_duplicate", [f["rule_id"] for f in q4.json["findings"]])
        dis_para = self.client.post(
            f"{ROOT}/drafts/{rid1}/findings/{para['finding_id']}/dismiss",
            headers={**ALICE, "Idempotency-Key": f"dis2-{uuid4()}"},
            json={
                "expected_revision": 1,
                "profile_revision": 0,
                "expected_related_revision": 2,
                "reason": "Reviewed paraphrase",
            },
        )
        self.assertEqual(dis_para.status_code, 200)
        self.assertEqual(dis_para.json["state"], "dismissed")

        # Changed evidence for the same paraphrase reopens the finding.
        edit_peer2 = self.client.put(
            f"{ROOT}/drafts/{rid2}",
            headers={**ALICE, "Idempotency-Key": f"ed2-{uuid4()}"},
            json={
                "expected_revision": 2,
                "profile_revision": 0,
                "wording": "The system shall reply rapidly and be easy to use.",
            },
        )
        self.assertEqual(edit_peer2.status_code, 200, edit_peer2.text)
        q5 = self.client.post(
            f"{ROOT}/drafts/{rid1}/quality",
            headers={**ALICE, "Idempotency-Key": f"q5-{uuid4()}"},
            json={"profile_revision": 0, "checks": ["duplicate_detection"]},
        )
        self.assertEqual(q5.status_code, 200)
        para_after = next(f for f in q5.json["findings"] if f["finding_id"] == para["finding_id"])
        self.assertEqual(para_after["state"], "reopened")

        stale = self.client.post(
            f"{ROOT}/drafts/{rid1}/findings/{para['finding_id']}/dismiss",
            headers={**ALICE, "Idempotency-Key": str(uuid4())},
            json={"expected_revision": 1, "expected_related_revision": 2, "reason": "Old review"},
        )
        self.assertEqual(stale.status_code, 409)

        # Cross-account isolation and missing skill denial
        self.assertEqual(
            self.client.get(f"{ROOT}/drafts/{rid1}/findings", headers=BOB).status_code, 404
        )
        self.configure(skills=["requirement_review", extraction.SKILL])
        self.assertEqual(
            self.client.post(
                f"{ROOT}/drafts/{rid1}/quality",
                headers={**ALICE, "Idempotency-Key": f"deny-{uuid4()}"},
                json={"profile_revision": 0, "checks": ["ambiguity_detection"]},
            ).status_code,
            403,
        )

    def test_replay_scope_and_revocation(self):
        rid, _ = self._seed_two_drafts()
        path = f"{ROOT}/drafts/{rid}"
        headers = {**ALICE, "Idempotency-Key": str(uuid4())}
        body = {"checks": [rules.AMBIGUITY_SKILL]}

        def analyze(data):
            return self.client.post(path + "/quality", headers=headers, json=data)

        first = analyze(body)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json, analyze(body).json)
        self.assertEqual(analyze({}).status_code, 409)
        other = path.replace("/cfw/", "/fleat/")
        self.assertEqual(self.client.get(other + "/findings", headers=ALICE).status_code, 404)
        fid = first.json["findings"][0]["finding_id"]
        url = f"{path}/findings/{fid}/dismiss"
        decision = {"expected_revision": 1, "reason": "Confirmed exception"}
        key = {**ALICE, "Idempotency-Key": str(uuid4())}

        def dismiss(**changes):
            return self.client.post(url, headers=key, json={**decision, **changes})

        self.assertEqual(dismiss(expected_revision=2).status_code, 409)
        self.assertEqual(dismiss(reason="  ").status_code, 400)
        self.configure(skills=["requirement_review", extraction.SKILL])
        self.assertEqual(dismiss().status_code, 403)
        self.assertEqual(analyze(body).status_code, 403)
        self.configure()
        result = dismiss()
        self.assertEqual(result.status_code, 200, result.text)
        self.assertTrue(result.json["dismissed_by"] and result.json["dismissed_at"])
        self.assertEqual(result.json, dismiss().json)
        self.assertEqual(dismiss(reason="Changed").status_code, 409)
        self.configure(skills=["requirement_review", extraction.SKILL])
        self.assertEqual(dismiss().status_code, 403)

    def test_reviewer_role_required(self):
        app.config["AI_AGENT_ADMINS"] = "alice"
        saved = self.client.put(
            ROOT + "/profile",
            headers={**ALICE, "Idempotency-Key": str(uuid4())},
            json={"expected_revision": 0, "policy": uploads.policy(decision_owner="bob")},
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        self.addCleanup(uploads.Integration.clear_profile, self, saved.json["profile_id"])
        src = self.upload("review.md", b"The server shall respond quickly.", profile_revision="1")

        def post(path, **body):
            return self.client.post(
                ROOT + path,
                headers={**ALICE, "Idempotency-Key": str(uuid4())},
                json={"profile_revision": 1, **body},
            )

        ext = post(f"/sources/{src['source_id']}/extract", source_revision=1)
        rid = ext.json["blocks"][0]["requirement_ids"][0]
        issue = post(f"/drafts/{rid}/quality").json["findings"][0]
        result = post(
            f"/drafts/{rid}/findings/{issue['finding_id']}/dismiss",
            expected_revision=1,
            reason="Author decision",
        )
        self.assertEqual(result.status_code, 403)

    def test_upgrade_rollback(self):
        self._seed_two_drafts()
        migration = Path("services/ai_agent/storage/migrations/047_requirement_quality.sql")
        schema = f"req_qual_{uuid4().hex[:8]}"
        with connect(app.config["AI_DATABASE"]) as db, db.transaction(force_rollback=True):
            db.execute(f"CREATE SCHEMA {schema}")
            db.execute(f"SET LOCAL search_path={schema},public")
            for table in ("ai_req_requirements", "ai_req_versions"):
                db.execute(f"CREATE TABLE {table} (LIKE public.{table} INCLUDING ALL)")
                db.execute(f"INSERT INTO {table} SELECT * FROM public.{table}")
            with db.transaction(force_rollback=True):
                db.execute(migration.read_text(encoding="utf-8"))
                self.assertFalse(db.execute("SELECT * FROM ai_req_findings").fetchall())
            self.assertIsNone(
                db.execute(
                    "SELECT to_regclass(%s) AS t", (f"{schema}.ai_req_findings",)
                ).fetchone()["t"]
            )
