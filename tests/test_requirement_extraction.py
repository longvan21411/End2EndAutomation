"""Labeled English v1 fixtures and disposable draft history checks."""

import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from app import app
from services.ai_agent.agents import requirement_extraction as rules
from services.ai_agent.storage.database import connect
from tests import test_requirement_sources as uploads
from tests.test_ai_chat import ALICE, BOB

ROOT = uploads.ROOT.removesuffix("sources")
EXAMPLE = (
    "When offline, the client shall retain drafts and shall retry synchronization "
    "on reconnect unless the user cancels."
)
LABELS = [
    ["When offline, the client", "shall retain drafts"],
    [
        "When offline, the client",
        "shall retry synchronization on reconnect unless the user cancels.",
    ],
]


def parse(text, **locator):
    return rules.extract({"wording": text, "status": "read", "locator": locator})


class Extraction(unittest.TestCase):
    def test_labels(self):
        text = "État. " + EXAMPLE
        outcome, drafts = parse(text)
        self.assertEqual(outcome, "candidate")
        self.assertEqual(len(drafts), 2)
        for d, label in zip(drafts, LABELS):
            self.assertEqual([text[s["start"] : s["end"]] for s in d["spans"]], label)
            self.assertEqual(d["flags"], ["exception_scope"])
            f = d["fields"]
            self.assertEqual(
                (f["trigger"], f["actor"], f["modality"]), ("When offline", "the client", "shall")
            )
            for k in ("unit", "constraint", "rationale", "level", "behavior"):
                self.assertIsNone(f[k])
        self.assertIsNone(drafts[0]["fields"]["exception"])
        self.assertEqual(drafts[1]["fields"]["exception"], "unless the user cancels")
        self.assertEqual(drafts[1]["fields"]["condition"], "on reconnect")

    def test_fields(self):
        f = parse("The server must not send reports within 20 ms because users opt out.")[1][0][
            "fields"
        ]
        self.assertEqual((f["action"], f["object"], f["negation"]), ("send", "reports", "not"))
        self.assertEqual(
            (f["constraint"], f["unit"], f["rationale"]),
            ("within 20 ms", "ms", "because users opt out"),
        )
        drafts = parse("A shall wait and B should continue.")[1]
        self.assertEqual([d["fields"]["actor"] for d in drafts], ["A", "B"])
        self.assertEqual(drafts[1]["wording"], "B should continue.")

    def test_ambiguity(self):
        draft = parse("Must stop or must restart.")[1][0]
        self.assertIsNone(draft["fields"]["actor"])
        self.assertEqual(draft["flags"], ["uncertain_split", "unknown_actor"])
        self.assertEqual(
            parse("The client shall save and close.")[1][0]["flags"], ["uncertain_split"]
        )

    def test_limits_and_examples(self):
        self.assertEqual(parse("E.g. A must stop."), ("example", []))
        self.assertEqual(parse("For example, A must stop."), ("example", []))
        self.assertEqual(parse("Example: A must stop."), ("example", []))
        self.assertEqual(parse(EXAMPLE, headings=["Examples"]), ("example", []))
        self.assertEqual(parse("Offline mode is available."), ("context", []))
        self.assertEqual(parse("A shall stop. " * 65), ("too_many_clauses", []))
        self.assertEqual(parse("x" * 16001), ("too_long", []))


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh")
class Integration(unittest.TestCase):
    setUp = uploads.Integration.setUp
    upload = uploads.Integration.upload

    def configure(self, grant=True):
        uploads.Integration.configure(self)
        profiles = json.loads(app.config["AI_USER_AGENTS"])
        if grant:
            for profile in profiles:
                profile["skills"]["requirement"].append(rules.SKILL)
        app.config["AI_USER_AGENTS"] = json.dumps(profiles)

    def call(self, path, body=None, code=200, key=None, user=ALICE):
        method = "GET" if body is None else "PUT" if "/drafts/" in path else "POST"
        r = self.client.open(
            path, method=method, json=body, headers={**user, "Idempotency-Key": key or str(uuid4())}
        )
        self.assertEqual(r.status_code, code, r.text[:500])
        return r.json

    def test_recovery(self):
        data = (
            "Offline mode is available.\n\n" + EXAMPLE + "\n\nExample: the client must exit."
        ).encode()
        path = uploads.ROOT + "/" + self.upload("r.md", data)["source_id"]
        url = path + "/extract"
        blocks = self.call(path + "/1")["items"]
        self.call(url, {"source_revision": 1, "after_block": blocks[1]["block_id"]}, 409)
        start = self.call(url, {"source_revision": 1, "limit": 1})
        self.assertEqual(start["status"], "partial")
        self.assertEqual(start["blocks"][0]["outcome"], "context")
        body = {"source_revision": 1, "after_block": start["next_block"]}
        key = str(uuid4())
        with patch.object(rules, "extract", side_effect=[rules.extract(blocks[1]), RuntimeError]):
            self.assertEqual(self.call(url, body, 503, key)["status"], "failed")
        self.assertFalse(self.call(ROOT + "drafts")["items"])
        done = self.call(url, body, key=key)
        self.assertEqual(done["status"], "complete")
        self.assertEqual(done, self.call(url, body, key=key))
        self.call(url, {"source_revision": 1}, 409, key)
        self.assertEqual(done["blocks"][1]["outcome"], "example")
        ids = done["blocks"][0]["requirement_ids"]
        self.assertEqual(len(ids), 2)
        queue = self.call(ROOT + "review-queue")["items"]
        self.assertCountEqual([r["requirement_id"] for r in queue], ids)
        for rid, label in zip(ids, LABELS):
            draft = self.call(ROOT + "drafts/" + rid)
            block = blocks[draft["ordinal"]]
            self.assertEqual(draft["locator"], block["locator"])
            self.assertEqual(draft["block_id"], block["block_id"])
            self.assertEqual(draft["sentence"], EXAMPLE)
            self.assertEqual(draft["status"], "draft")
            self.assertEqual(draft["related"], [i for i in ids if i != rid])
            self.assertEqual(
                [block["wording"][s["start"] : s["end"]] for s in draft["spans"]], label
            )
        target = ROOT + "drafts/" + ids[0]
        change = {"expected_revision": 1, "wording": "Reviewed text."}
        key = str(uuid4())
        saved = self.call(target, change, key=key)
        self.assertEqual(saved, self.call(target, change, key=key))
        self.call(target, change, 409)
        self.call(target, {**change, "approved": True}, 400)
        self.assertEqual(self.call(url, body)["blocks"], done["blocks"])
        self.assertEqual(self.call(target + "/1")["wording"], " ".join(LABELS[0]))
        current = self.call(target)
        self.assertEqual(
            (current["revision"], current["parent"], current["wording"]), (2, 1, "Reviewed text.")
        )
        self.call(target + "/3", code=404)
        self.assertEqual(len(self.call(ROOT + "drafts")["items"]), 2)
        self.factory.assert_not_called()

    def test_changed(self):
        path = uploads.ROOT + "/" + self.upload("r.txt", b"A shall stop.")["source_id"]
        url = path + "/extract"
        result = self.call(url, {"source_revision": 1})
        target = ROOT + "drafts/" + result["blocks"][0]["requirement_ids"][0]
        self.assertFalse(self.call(ROOT + "review-queue")["items"])
        for user, p in ((BOB, target), (ALICE, target.replace("cfw", "fleat"))):
            self.call(p, code=404, user=user)
            self.call(p, {"expected_revision": 1, "wording": "X"}, 404, user=user)
        self.upload("r.txt", b"A shall wait.", revision=1)
        self.assertTrue(self.call(ROOT + "review-queue")["items"][0]["source_changed"])
        self.assertEqual(self.call(target)["sentence"], "A shall stop.")
        self.call(url, {"source_revision": 1}, 409)
        self.call(target, {"expected_revision": 1, "wording": "X"}, 409)
        self.call(url, {"source_revision": 2})
        self.assertEqual(len(self.call(ROOT + "drafts")["items"]), 2)
        self.client.delete(path, headers=ALICE)
        self.call(target, code=404)
        self.assertFalse(self.call(ROOT + "drafts")["items"])

    def test_profile_and_revocation(self):
        app.config["AI_AGENT_ADMINS"] = "alice"
        saved = self.client.put(
            ROOT + "profile",
            headers={**ALICE, "Idempotency-Key": str(uuid4())},
            json={"expected_revision": 0, "policy": uploads.policy(decision_owner="bob")},
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        self.addCleanup(uploads.Integration.clear_profile, self, saved.json["profile_id"])
        src = self.upload("r.md", b"A must stop.", profile_revision="1")
        url = uploads.ROOT + "/" + src["source_id"] + "/extract"
        self.call(url, {"source_revision": 1}, 409)
        body = {"source_revision": 1, "profile_revision": 1}
        original = rules.extract

        def revoke(block):
            self.configure(False)
            return original(block)

        with patch.object(rules, "extract", revoke):
            self.call(url, body, 403)
        self.call(ROOT + "drafts", code=403)
        self.configure()
        self.assertFalse(self.call(ROOT + "drafts")["items"])
        self.call(url, body)
        row = self.call(ROOT + "drafts")["items"][0]
        self.assertRegex(row["requirement_key"], r"^REQ-\d{4}$")
        target = ROOT + "drafts/" + row["requirement_id"]
        self.call(target, {"expected_revision": 1, "profile_revision": 1, "wording": "Edit"}, 403)
        changed = self.client.put(
            ROOT + "profile",
            headers={**ALICE, "Idempotency-Key": str(uuid4())},
            json={"expected_revision": 1, "policy": uploads.policy()},
        )
        self.assertEqual(changed.status_code, 200, changed.text)
        self.assertTrue(self.call(ROOT + "review-queue")["items"][0]["profile_changed"])
        self.call(url, body, 409)
        self.call(target, {"expected_revision": 1, "profile_revision": 2, "wording": "Edit"}, 409)

    def test_formats(self):
        for kind, content in uploads.examples().items():
            with self.subTest(kind=kind):
                src = self.upload("fixture." + kind, content)
                url = uploads.ROOT + "/" + src["source_id"] + "/extract"
                result = self.call(url, {"source_revision": 1})
                self.assertEqual(result["status"], src["status"])
                self.assertEqual(result["skipped"], int(kind in ("xlsx", "pdf")))
                ids = [rid for b in result["blocks"] for rid in b["requirement_ids"]]
                self.assertEqual(len(ids), 2 if kind == "pdf" else 1)
                for rid in ids:
                    d = self.call(ROOT + "drafts/" + rid)
                    self.assertEqual(d["wording"], uploads.CLAUSE)
                    self.assertEqual(d["locator"], result["blocks"][d["ordinal"]]["locator"])

    def test_competing_edits(self):
        src = self.upload("race.txt", b"The client must wait.")
        result = self.call(
            uploads.ROOT + "/" + src["source_id"] + "/extract", {"source_revision": 1}
        )
        path = ROOT + "drafts/" + result["blocks"][0]["requirement_ids"][0]

        def edit(wording):
            return (
                app.test_client()
                .put(
                    path,
                    headers={**ALICE, "Idempotency-Key": str(uuid4())},
                    json={"expected_revision": 1, "wording": wording},
                )
                .status_code
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(edit, ["One", "Two"]), [200, 409])
        self.assertEqual(self.call(path)["revision"], 2)

    def test_upgrade(self):
        self.upload("r.md", b"A must stop.")
        migration = Path("services/ai_agent/storage/migrations/045_requirement_extraction.sql")
        with connect(app.config["AI_DATABASE"]) as db, db.transaction(force_rollback=True):
            db.execute("CREATE SCHEMA extraction_upgrade")
            db.execute("SET LOCAL search_path=extraction_upgrade,public")
            for table in ("ai_req_sources", "ai_req_source_blocks"):
                db.execute(f"CREATE TABLE {table} (LIKE public.{table} INCLUDING ALL)")
                db.execute(f"INSERT INTO {table} SELECT * FROM public.{table}")
            with db.transaction(force_rollback=True):
                db.execute(migration.read_text())
                self.assertFalse(db.execute("SELECT * FROM ai_req_requirements").fetchall())
            self.assertIsNone(
                db.execute(
                    "SELECT to_regclass('extraction_upgrade.ai_req_requirements') AS t"
                ).fetchone()["t"]
            )
            self.assertEqual(
                db.execute("SELECT wording FROM ai_req_source_blocks").fetchone()["wording"],
                "A must stop.",
            )
