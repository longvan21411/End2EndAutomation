"""Synthetic project profile contracts. Use the disposable RAG database."""

import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from threading import Barrier
from uuid import uuid4

from langchain_core.messages import AIMessage
from pydantic import ValidationError

from app import app
from services.ai_agent.agents import registry
from services.ai_agent.agents.requirement_profile import Policy
from services.ai_agent.run_scheduled import run_due
from services.ai_agent.storage.database import connect
from tests import test_ai_chat
from tests.test_ai_agent import BASE
from tests.test_ai_chat import ALICE, BOB, USAGE
from tests.test_requirement_knowledge import reference

ROOT = BASE + "/agents/{}/requirements/"


def policy(definition="Response time", **overrides):
    return {
        "glossary": {"Latency": definition},
        "aliases": {"RT": "delay", "delay": "Latency"},
        "units": {"RT": "ms"},
        "stakeholders": {
            "alice": {"role": "owner", "responsibility": "Decide release"},
            "bob": {"role": "reviewer", "responsibility": "Check units"},
        },
        "decision_owner": "alice",
        "review_roles": ["reviewer"],
        "mandatory_fields": ["actor", "outcome"],
        "id_format": "REQ-####",
    } | overrides


class Validation(unittest.TestCase):
    def test_terms(self):
        rules = Policy.model_validate(policy())
        terms = rules.resolve(["rt", "Latency", "absent"])
        self.assertEqual(terms["rt"], terms["Latency"])
        self.assertEqual(terms["rt"]["unit"], "ms")
        self.assertEqual(terms["absent"], {"status": "unknown"})

    def test_rules(self):
        for bad in [
            {"aliases": {"RT": "Rt"}},
            {"aliases": {"RT": "delay", "delay": "RT"}},
            {"aliases": {"RT": "missing"}},
            {"aliases": {"RT": "Latency", "latency": "RT"}},
            {"units": {"RT": "s", "delay": "ms"}},
            {"units": {"RT": "s", " RT": "ms"}},
            {"decision_owner": "unknown"},
            {"review_roles": ["unknown"]},
            {"mandatory_fields": ["name", "NAME"]},
            {"id_format": ".*"},
            {"precedence": ["unknown"]},
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                Policy.model_validate(policy(**bad))

    def test_precedence(self):
        pins = [
            {"document_id": str(uuid4()), "revision": 1, "edition": "1", "kind": k}
            for k in ("decision", "template")
        ]
        for order in ([], ["decision", "decision"], ["template", "decision"]):
            with self.assertRaises(ValidationError):
                Policy.model_validate(policy(guidance=pins, precedence=order))


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh")
class Profiles(unittest.TestCase):
    def setUp(self):
        test_ai_chat.ChatTests.setUp(self)
        app.config["AI_AGENT_ADMINS"] = "alice"
        self.configure()
        self.factory.return_value.invoke.return_value = AIMessage(
            content="Review", usage_metadata=USAGE
        )
        self.created = set()
        self.addCleanup(self.cleanup_profiles)

    def cleanup_profiles(self):
        with connect(app.config["AI_DATABASE"]) as db:
            db.execute(
                "DELETE FROM ai_req_profiles WHERE profile_id=ANY(%s::uuid[])",
                (list(self.created),),
            )

    def configure(self, ids=()):
        profiles = []
        for project in (registry.CFW, registry.FLEAT):
            profile = project.model_dump(mode="json")
            profile["skills"].update(
                requirement=["requirement_review", "requirement_search", "requirement_summary"],
                tool=["chat"],
            )
            profile["documents"] = list(ids)
            profiles.append(profile)
        app.config["AI_USER_AGENTS"] = json.dumps(profiles)

    def save(self, data, revision=0, project="cfw", key=None, user=ALICE, code=200):
        r = self.client.put(
            ROOT.format(project) + "profile",
            headers={**user, "Idempotency-Key": key or str(uuid4())},
            json={"expected_revision": revision, "policy": data},
        )
        self.assertEqual(r.status_code, code, r.text)
        if code == 200 and not revision:
            self.created.add(r.json["profile_id"])
        return r.json

    def resolve(self, project="cfw", revision=1, user=ALICE, code=200):
        r = self.client.post(
            ROOT.format(project) + "profile/resolve",
            headers=user,
            json={"profile_revision": revision, "terms": ["RT"]},
        )
        self.assertEqual(r.status_code, code, r.text)
        return r.json

    def session(self, user=ALICE):
        r = self.client.post(BASE + "/sessions", headers=user, json={"agent_id": "cfw"})
        sid = r.json["session_id"]
        self.addCleanup(self.client.delete, BASE + "/sessions/" + sid, headers=user)
        return sid

    def test_scope_history_refresh(self):
        identity = self.save(policy())
        self.save(policy("Recovery time", units={"Latency": "s"}), project="fleat")
        self.assertEqual(self.resolve()["terms"]["RT"]["definition"], "Response time")
        self.assertEqual(self.resolve("fleat")["terms"]["RT"]["definition"], "Recovery time")
        sid = self.session()
        body = {
            "message": "Review this requirement: RT shall be bounded.",
            "session_id": sid,
            "use_documents": False,
        }
        headers = {**ALICE, "Idempotency-Key": "original-review"}
        reply = self.client.post(BASE + "/chat", headers=headers, json=body)
        self.assertEqual(reply.status_code, 200, reply.text)
        original = reply.json["retrieval"]["requirement_profile"]
        self.assertEqual(original["digest"], identity["digest"])
        self.assertEqual(original["terms"]["RT"]["unit"], "ms")
        self.assertNotIn("Response time", str(self.factory.return_value.invoke.call_args))
        self.save(policy("Revised latency"), 1)
        self.resolve(code=409)
        self.assertEqual(
            self.client.post(BASE + "/chat", headers=ALICE, json=body).status_code, 409
        )
        self.assertEqual(
            self.client.post(BASE + "/chat", headers=headers, json=body).json, reply.json
        )
        self.factory.return_value.invoke.assert_called_once()
        old = self.client.get(ROOT.format("cfw") + "profile/1", headers=ALICE).json
        self.assertEqual(old["policy"]["glossary"]["Latency"], "Response time")
        self.assertEqual(old["active_revision"], 2)
        workflow = self.client.get(BASE + "/workflows/" + reply.json["workflow_id"], headers=ALICE)
        self.assertEqual(workflow.json["result"]["retrieval"]["requirement_profile"], original)
        fresh = self.client.post(
            BASE + "/chat", headers=ALICE, json={**body, "session_id": self.session()}
        )
        self.assertEqual(
            fresh.json["retrieval"]["requirement_profile"]["terms"]["RT"]["definition"],
            "Revised latency",
        )

    def test_revocation(self):
        self.save(policy(), user=BOB, code=403)
        self.save(policy())
        self.resolve(user=BOB)
        sid = self.session(BOB)
        request = {"session_id": sid, "message": "Review requirement RT", "use_documents": False}
        reply = self.client.post(BASE + "/chat", headers=BOB, json=request)
        self.assertEqual(reply.status_code, 200, reply.text)
        revised = policy(review_roles=["owner"])
        del revised["stakeholders"]["bob"]
        self.save(revised, 1)
        self.resolve(user=BOB, code=403)
        for path in (
            ROOT.format("cfw") + "profile/1",
            BASE + "/sessions/" + sid,
            BASE + "/workflows/" + reply.json["workflow_id"],
        ):
            denied = self.client.get(path, headers=BOB)
            self.assertEqual(denied.status_code, 403, denied.text)
            self.assertNotIn("Response time", denied.text)
        self.assertEqual(
            self.client.post(BASE + "/chat", headers=BOB, json=request).status_code, 403
        )
        self.factory.return_value.invoke.assert_called_once()

    def test_schedule_requires_current_policy(self):
        app.config["AI_SCHEDULED_SUBJECTS"] = "alice"
        self.save(policy())
        reply = self.client.post(
            BASE + "/chat",
            headers={**ALICE, "Idempotency-Key": str(uuid4())},
            json={
                "session_id": self.session(),
                "message": "Review this requirement: RT",
                "scheduled_for": datetime.now(UTC).isoformat(),
                "use_documents": False,
            },
        )
        self.assertEqual(reply.status_code, 202, reply.text)
        self.save(policy("Revised latency"), 1)
        run_due(app)
        status = self.client.get(BASE + "/workflows/" + reply.json["workflow_id"], headers=ALICE)
        self.assertEqual(status.json["step"], "revoked")
        self.factory.assert_not_called()

    def test_competing_edits(self):
        first = self.save(policy(), key="create")
        self.assertEqual(self.save(policy(), key="create"), first)
        self.save(policy("changed"), key="create", code=409)
        barrier = Barrier(2)

        def edit(value):
            barrier.wait(timeout=10)
            result = app.test_client().put(
                ROOT.format("cfw") + "profile",
                headers={**ALICE, "Idempotency-Key": value},
                json={"expected_revision": 1, "policy": policy(value)},
            )
            return result.status_code, value

        with ThreadPoolExecutor(max_workers=2) as threads:
            results = dict(threads.map(edit, ["first", "second"]))
        self.assertEqual(set(results), {200, 409})
        self.assertEqual(self.resolve(revision=2)["terms"]["RT"]["definition"], results[200])
        self.save(policy("stale"), 1, code=409)
        self.assertEqual(
            self.client.get(ROOT.format("cfw") + "profile", headers=ALICE).json["revision"], 2
        )

    def test_guidance(self):
        url = ROOT.format("cfw") + "knowledge"
        pins = []
        for kind, text in (
            ("template", "Release approval"),
            ("decision", "Release approval needs two votes."),
            ("standard", "Release approval standard"),
        ):
            response = self.client.post(
                url, headers=ALICE, json=reference(text, title=kind, kind=kind)
            )
            self.assertEqual(response.status_code, 201, response.text)
            did = response.json["document_id"]
            self.addCleanup(self.client.delete, BASE + "/documents/" + did, headers=ALICE)
            pins.append({"document_id": did, "revision": 1, "kind": kind, "edition": "2026.1"})
        rules = policy(guidance=pins[:2], precedence=["decision", "template"])
        self.save(rules, code=403)
        self.configure([p["document_id"] for p in pins])
        self.save(rules, project="fleat", code=403)
        self.save({**rules, "guidance": [pins[0], dict(pins[1], edition="old")]}, code=403)
        head = self.save(rules)
        self.resolve(user=BOB, code=403)
        query = {"query": "Release approval", "top_k": 1}
        self.assertEqual(
            self.client.post(url + "/search", headers=ALICE, json=query).status_code, 409
        )
        query["profile_revision"] = 1
        hits = self.client.post(url + "/search", headers=ALICE, json=query).json
        self.assertEqual(hits["requirement_profile"], head)
        self.assertEqual(hits["matches"][0]["citation"]["document_id"], pins[1]["document_id"])
        summary = self.client.post(url + "/summary", headers=ALICE, json={**query, "top_k": 5}).json
        self.assertEqual(
            [c["document_id"] for c in summary["citations"]],
            [pins[1]["document_id"], pins[0]["document_id"]],
        )
        self.assertEqual(
            self.client.post(
                BASE + "/documents/" + pins[1]["document_id"] + "/retire",
                headers=ALICE,
                json={"revision": 1},
            ).status_code,
            204,
        )
        self.resolve(code=403)
        self.assertEqual(
            self.client.post(url + "/summary", headers=ALICE, json=query).status_code, 403
        )
        self.save(policy(), 1)
        self.resolve(revision=2)
        self.factory.assert_not_called()

    def test_upgrade(self):
        migration = Path("services/ai_agent/storage/migrations/043_requirement_profiles.sql")
        with connect(app.config["AI_DATABASE"]) as db, db.transaction(force_rollback=True):
            db.execute("CREATE SCHEMA requirement_upgrade")
            db.execute("SET LOCAL search_path=requirement_upgrade,public")
            db.execute("CREATE TABLE ai_sessions(session_id uuid PRIMARY KEY)")
            sid = uuid4()
            db.execute("INSERT INTO ai_sessions VALUES(%s)", (sid,))
            with db.transaction(force_rollback=True):
                db.execute(migration.read_text())
                self.assertEqual(
                    db.execute("SELECT count(*) AS n FROM ai_req_session_profiles").fetchone()["n"],
                    0,
                )
            self.assertIsNone(
                db.execute(
                    "SELECT to_regclass('requirement_upgrade.ai_req_profiles') AS t"
                ).fetchone()["t"]
            )
            self.assertEqual(
                db.execute("SELECT session_id FROM ai_sessions").fetchone()["session_id"], sid
            )
