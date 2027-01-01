import io
import json
import os
import unittest
from contextlib import nullcontext
from statistics import median
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

from tests import test_ai_chat
from tests.test_ai_agent import BASE
from tests.test_ai_chat import ALICE, BOB

ROOT = BASE + "/research/collections"


class ConflictTests(unittest.TestCase):
    def test_comparison(self):
        from services.ai_agent.storage.research import conflicts

        def compare(a, b, second="b"):
            return conflicts(
                [{"text": a, "references": [1]}, {"text": b, "references": [2]}],
                [{"citation": {"document_id": did}} for did in ("a", second)],
            )

        self.assertFalse(compare("https://one", "https://two"))
        self.assertFalse(compare("Limit: 5.", "LIMIT = 5"))
        self.assertFalse(compare("Limit: 5", "Limit: 6", second="a"))
        self.assertFalse(compare("Limit: 5", "Timeout: 6"))
        self.assertTrue(compare("Limit: 5", "Limit: 6"))
        self.assertTrue(compare("Clients must sign.", "Clients must not sign."))


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh")
class Collections(unittest.TestCase):
    setUp = test_ai_chat.ChatTests.setUp

    def create(self):
        result = self.client.post(ROOT, headers=ALICE, json={"name": str(uuid4())})
        self.assertEqual(result.status_code, 201, result.text)
        return ROOT + "/" + result.json["collection_id"]

    def test_lifecycle(self):
        path = self.create()
        data = {"members": [], "revision": 1, "name": "  " + str(uuid4()) + " ", "archived": False}
        self.assertEqual(self.client.put(path, headers=BOB, json=data).status_code, 404)
        self.assertEqual(self.client.get(ROOT, headers=BOB).json["items"], [])
        row = self.client.put(path, headers=ALICE, json=data).json
        self.assertEqual(row["name"], data["name"].strip())
        self.assertEqual(self.client.put(path, headers=ALICE, json=data).status_code, 409)
        self.assertEqual(
            self.client.post(ROOT, headers=ALICE, json={"name": row["name"].upper()}).status_code,
            409,
        )
        for rev in (2, 3):
            data.update(revision=rev, archived=rev == 2)
            self.assertEqual(
                self.client.put(path, headers=ALICE, json=data).json["revision"], rev + 1
            )
        self.assertEqual(self.client.post(ROOT, headers=ALICE, json={"name": " "}).status_code, 400)
        self.create()
        page = self.client.get(ROOT + "?limit=1", headers=ALICE).json
        more = self.client.get(
            ROOT, headers=ALICE, query_string={"cursor": page["next_cursor"]}
        ).json
        self.assertNotIn(page["items"][0], more["items"])

    def upload(self, user=ALICE, content="Orchid release handbook"):
        name = str(uuid4()) + ".txt"
        result = self.client.post(
            BASE + "/documents",
            headers=user,
            data={"file": (io.BytesIO((content + " " + name).encode()), name)},
        )
        self.assertEqual(result.status_code, 201, result.text)
        did = result.json["document_id"]
        self.addCleanup(self.client.delete, BASE + "/documents/" + did, headers=user)
        return {"document_id": did, "revision": 1}

    def test_evaluation_v1(self):
        """Frozen labels derived from the identifier and conflicting release cases."""
        labels = {
            "SYS-42": "Orchid SYS-42 ships Friday.",
            "SYS-420": "Orchid SYS-420 ships Monday.",
        }
        docs = {key: self.upload(content=sentence) for key, sentence in labels.items()}
        self.upload(content="Orchid SYS-42 ships Sunday.")
        paths = [self.create(), self.create()]
        pins = []
        for path, members in zip(paths, [list(docs.values()), [docs["SYS-420"]]]):
            data = {"name": str(uuid4()), "revision": 1, "archived": False, "members": members}
            row = self.client.put(path, headers=ALICE, json=data).json
            pins.append({"collection_id": row["collection_id"], "revision": 2})

        report = {}
        for mode in ("keyword", "hybrid"):
            times = []

            def request(path, payload, expected=200, user=ALICE):
                start = perf_counter()
                response = self.client.post(path, headers=user, json=payload)
                duration = (perf_counter() - start) * 1000
                self.assertEqual(response.status_code, expected, mode)
                if expected == 200:
                    times.append(duration)
                    fallback = any(
                        "Semantic search unavailable" in w for w in response.json["warnings"]
                    )
                    self.assertEqual(fallback, mode == "keyword")
                else:
                    self.assertNotIn("Orchid", response.text)
                    self.assertNotIn("matches", response.json)
                return response.json

            with (
                patch("services.ai_agent.rag.retrieve.search", side_effect=TimeoutError)
                if mode == "keyword"
                else nullcontext()
            ):
                search = paths[0] + "/search"
                query = {"revision": 2, "query": "SYS-42"}
                request(search, query, 404, BOB)
                request(search, {**query, "revision": 1}, 409)
                synthesis = {"collections": pins, "query": "Orchid"}
                request(BASE + "/research/synthesis", synthesis, 404, BOB)
                for key, doc in docs.items():
                    hits = request(search, {**query, "query": key})["matches"]
                    self.assertEqual(hits[0]["citation"]["document_id"], doc["document_id"])
                    self.assertTrue(
                        all(
                            h["citation"]["document_id"]
                            in {d["document_id"] for d in docs.values()}
                            for h in hits
                        )
                    )
                result = request(BASE + "/research/synthesis", synthesis)
                self.assertCountEqual([f["text"] for f in result["findings"]], labels.values())
                self.assertEqual(len(result["matches"]), len(labels))
                for finding in result["findings"]:
                    self.assertEqual(len(finding["references"]), 1)
                    index = finding["references"][0]
                    self.assertIn(index, range(1, len(labels) + 1))
                    hit = result["matches"][index - 1]
                    self.assertIn(finding["text"], hit["excerpt"])
                    key = next(k for k, text in labels.items() if text == finding["text"])
                    for field, value in docs[key].items():
                        self.assertEqual(hit["citation"][field], value)
            report[mode] = {
                "access_passed": 3,
                "top1_hits": len(docs),
                "grounded": len(result["findings"]),
                "median_ms": round(median(times), 1),
                "max_ms": round(max(times), 1),
            }
        print("research-evaluation-v1", json.dumps(report, sort_keys=True))

    def test_collection_search(self):
        path = self.create()
        pin = self.upload(content="Orchid SYS-42 manual")
        other = self.upload(content="Orchid SYS-420 overview")
        self.upload(content="Orchid SYS-42 outside")
        data = {"name": str(uuid4()), "members": [pin, other], "revision": 1, "archived": False}
        self.assertEqual(self.client.put(path, headers=ALICE, json=data).status_code, 200)

        def search(user=ALICE, **kwargs):
            payload = {"revision": 2, "query": "sys-42", **kwargs}
            return self.client.post(path + "/search", headers=user, json=payload)

        self.assertEqual(search(BOB).status_code, 404)
        self.assertEqual(search(revision=1).status_code, 409)
        self.assertEqual(search(top_k=21).status_code, 400)
        hits = search(query="Orchid").json["matches"]
        self.assertCountEqual(
            [h["citation"]["document_id"] for h in hits], [pin["document_id"], other["document_id"]]
        )
        semantic = next(h for h in hits if h["citation"]["document_id"] == other["document_id"])
        with patch("services.ai_agent.rag.retrieve.search", return_value=[semantic]):
            self.assertEqual(
                search(top_k=1).json["matches"][0]["citation"]["document_id"], pin["document_id"]
            )
            self.assertEqual(search(query="unrelated").json["matches"], [semantic])
        with patch("services.ai_agent.rag.retrieve.search", side_effect=TimeoutError):
            result = search().json
            self.assertTrue(result["warnings"])
            self.assertEqual(len(result["matches"]), 1)
            self.assertIsNone(result["matches"][0]["distance"])
            self.assertEqual(search(query="missing").json["matches"], [])
            url = BASE + "/documents/" + pin["document_id"] + "/reindex"
            self.assertEqual(self.client.post(url, headers=ALICE).status_code, 200)
            self.assertEqual(search().json["matches"], [])
        data.update(revision=2, archived=True, members=[other])
        self.assertEqual(self.client.put(path, headers=ALICE, json=data).status_code, 200)
        self.assertEqual(search(revision=3).status_code, 404)

    def test_synthesis(self):
        shared = self.upload(content="Orchid ships Friday.")
        other = self.upload(content="Orchid ships Friday. Separate guide.")
        self.upload(content="Orchid private notes.")
        paths = [self.create(), self.create()]
        pins = []
        for i, path in enumerate(paths):
            data = {
                "name": str(uuid4()),
                "revision": 1,
                "archived": False,
                "members": [shared, other] if i else [shared],
            }
            row = self.client.put(path, headers=ALICE, json=data).json
            pins.append({"collection_id": row["collection_id"], "revision": 2})

        def run(user=ALICE, collections=pins):
            return self.client.post(
                BASE + "/research/synthesis",
                headers=user,
                json={"collections": collections, "query": "Orchid"},
            )

        self.assertEqual(run(BOB).status_code, 404)
        self.assertEqual(run(collections=pins[:1] * 2).status_code, 400)
        self.assertEqual(run(collections=[pins[0], {**pins[1], "revision": 1}]).status_code, 409)
        response = run()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            response.json["findings"], [{"text": "Orchid ships Friday.", "references": [1, 2]}]
        )
        matches = response.json["matches"]
        self.assertEqual(len(matches), 2)
        for hit in matches:
            expected = pins if hit["citation"]["document_id"] == shared["document_id"] else pins[1:]
            self.assertCountEqual(
                [c["collection_id"] for c in hit["collections"]],
                [c["collection_id"] for c in expected],
            )
        data.update(archived=True, revision=2)
        self.assertEqual(self.client.put(paths[1], headers=ALICE, json=data).status_code, 200)
        self.assertEqual(run().status_code, 404)

    def test_review_lifecycle_and_conflicts(self):
        from services.ai_agent.storage import research
        from services.ai_agent.storage.database import connect

        first = self.upload(content="Orchid ships Friday.")
        second = self.upload(content="Orchid ships Monday.")
        paths = [self.create(), self.create()]
        pins = []
        for path, member in zip(paths, [first, second]):
            data = {"name": str(uuid4()), "revision": 1, "archived": False, "members": [member]}
            row = self.client.put(path, headers=ALICE, json=data).json
            pins.append({"collection_id": row["collection_id"], "revision": 2})

        def run():
            return self.client.post(
                BASE + "/research/synthesis",
                headers=ALICE,
                json={"query": "Orchid", "collections": pins},
            )

        project = str(uuid4())

        def review(revision, withdrawn=False, days=1):
            with connect(test_ai_chat.app.config["AI_DATABASE"]) as db:
                db.execute(
                    """WITH decision AS (
                    INSERT INTO ai_project_decisions(decision_id,project,proposer,digest,applied)
                    SELECT %s,%s,owner_id,content_hash,true FROM ai_documents WHERE document_id=%s
                    RETURNING *
                )
                INSERT INTO ai_project_sources
                (project,document_id,revision,document_revision,digest,category,audience,
                authority,expires_at,withdrawn,decision_id)
                SELECT project,%s,%s,1,digest,'overview','owner','guide',
                now()+%s*interval '1 day',%s,decision_id FROM decision""",
                    (
                        uuid4(),
                        project,
                        first["document_id"],
                        first["document_id"],
                        revision,
                        days,
                        withdrawn,
                    ),
                )

        review(1, days=-1)
        result = run().json
        self.assertEqual(result["conflicts"], [])
        self.assertEqual(len(result["matches"]), 1)
        self.assertEqual(result["matches"][0]["freshness"]["status"], "unknown")
        self.assertIn("expired", " ".join(result["warnings"]))
        review(2)
        response = run()
        self.assertNotIn(project, response.text)
        self.assertEqual(response.json["conflicts"], [{"references": [1, 2]}])
        self.assertTrue(any(m["freshness"]["expires_at"] for m in response.json["matches"]))
        rank = research.ranked

        def withdraw(*args):
            hits = rank(*args)
            review(3, withdrawn=True)
            return hits

        with patch.object(research, "ranked", side_effect=withdraw):
            self.assertEqual(run().status_code, 409)
        self.assertNotIn("Friday", run().text)
        result = self.client.post(
            paths[0] + "/search", headers=ALICE, json={"query": "Orchid", "revision": 2}
        )
        self.assertEqual(result.json["matches"], [])

    def test_structured_documents(self):
        from tests.test_requirement_sources import CLAUSE, examples

        files = examples()
        url = BASE + "/documents"
        for kind, key, value in [
            ("docx", "paragraph", 1),
            ("xlsx", "range", "A1:B1"),
            ("json", "pointer", "/a~1b~0/0"),
        ]:
            with self.subTest(kind=kind):
                name = f"{uuid4()}.{kind}"
                result = self.client.post(
                    url, headers=ALICE, data={"file": (io.BytesIO(files[kind]), name)}
                )
                self.assertEqual(result.status_code, 201, result.text)
                doc = url + "/" + result.json["document_id"]
                self.addCleanup(self.client.delete, doc, headers=ALICE)
                preview = result.json["preview"]
                self.assertEqual(preview[0]["locator"][key], value)
                if kind == "xlsx":
                    self.assertEqual(result.json["chunk_count"], 1)
                query = {"query": CLAUSE, "top_k": 1}
                hits = self.client.post(BASE + "/search", json=query, headers=ALICE).json["matches"]
                self.assertEqual(hits[0]["citation"][key], value)
                self.assertEqual(self.client.get(doc, headers=BOB).status_code, 404)
                self.assertEqual(
                    self.client.post(doc + "/reindex", headers=ALICE).json["revision"], 2
                )
                self.assertEqual(self.client.delete(doc, headers=ALICE).status_code, 204)
        for name, raw in [
            ("bad.docx", b"bad"),
            ("bad.xlsx", files["docx"]),
            ("bad.json", b'{"key":1,"key":2}'),
        ]:
            result = self.client.post(url, headers=ALICE, data={"file": (io.BytesIO(raw), name)})
            self.assertEqual(result.status_code, 400, result.text)

    def test_members(self):
        path = self.create()
        pin = self.upload()
        data = {"name": str(uuid4()), "category": "architecture", "archived": False, "revision": 1}
        for invalid in [[self.upload(BOB)], [pin, pin], [{**pin, "revision": 2}]]:
            self.assertEqual(
                self.client.put(path, headers=ALICE, json={**data, "members": invalid}).status_code,
                404,
            )
        data["members"] = [pin]
        row = self.client.put(path, headers=ALICE, json=data).json
        self.assertEqual(row["members"], [pin])
        self.assertEqual(row["category"], "architecture")
        data.update(members=[], revision=2)
        self.assertEqual(self.client.put(path, headers=ALICE, json=data).json["members"], [])
        self.assertEqual(
            self.client.get(BASE + "/documents/" + pin["document_id"], headers=ALICE).status_code,
            200,
        )

    def assignment(self):
        from app import app

        app.config.update(AI_AGENT_ADMINS="alice", AI_USER_AGENTS="")
        path = self.create()
        pin = self.upload()
        targets = self.client.get(BASE + "/research/targets", headers=ALICE).json["targets"]
        data = {
            "name": str(uuid4()),
            "members": [pin],
            "revision": 1,
            "archived": False,
            "assignments": {k: targets[k]["version"] for k in ("cfw", "fleat")},
        }
        response = self.client.put(path, json=data, headers=ALICE)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json["assignments"], data["assignments"])
        return path, {**data, "revision": 2}

    def test_collection_playground(self):
        from langchain_core.messages import AIMessage

        from services.ai_agent.agents.registry import CORE

        path, data = self.assignment()
        pin = {"collection_id": path.split("/")[-1], "revision": 2}
        profile = {
            "id": "research_trial",
            "name": "Trial",
            "instructions": "Use sources.",
            "skills": {**CORE, "research": ["knowledge"]},
            "documents": [self.upload(content="Orchid release handbook private")["document_id"]],
        }
        body = {
            "agent_id": profile["id"],
            "creating": True,
            "draft": {"profile": profile, "revision": 0, "enabled": False},
            "prompt": "Orchid release handbook",
            "collection": pin,
        }

        def run(**changes):
            return self.client.post(
                BASE + "/agents/playground",
                headers={**ALICE, "Idempotency-Key": str(uuid4())},
                json={**body, **changes},
            )

        self.assertEqual(run(collection={**pin, "revision": 1}).status_code, 409)
        self.assertEqual(run(collection={**pin, "collection_id": str(uuid4())}).status_code, 404)
        self.assertEqual(run(draft=None).status_code, 403)
        self.factory.return_value.invoke.return_value = AIMessage(
            content="Orchid release [1].", usage_metadata=test_ai_chat.USAGE
        )
        response = run()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            response.json["collection"],
            {
                **pin,
                "name": data["name"],
                "eligible": 1,
                "matched": 1,
                "review_excluded": 0,
                "scope_excluded": 0,
            },
        )
        self.assertEqual(
            [hit["citation"]["document_id"] for hit in response.json["evidence"]],
            [data["members"][0]["document_id"]],
        )
        self.assertEqual(
            self.client.put(path, headers=ALICE, json={**data, "archived": True}).status_code, 200
        )
        self.assertEqual(run().status_code, 404)

    def test_monitoring(self):
        def monitor(user=ALICE):
            response = self.client.get(BASE + "/research/monitoring", headers=user)
            self.assertEqual(response.status_code, 200, response.text)
            return response.json

        before, other = monitor(), monitor(BOB)
        path, data = self.assignment()
        current = monitor()
        self.assertEqual(monitor(BOB), other)
        self.assertEqual(current["collections"]["active"], before["collections"]["active"] + 1)
        self.assertEqual(current["indexing"]["ready"], before["indexing"]["ready"] + 1)
        self.assertGreater(current["indexing"]["chunks"], before["indexing"]["chunks"])
        self.assertGreater(current["indexing"]["tokens"], before["indexing"]["tokens"])
        doc = BASE + "/documents/" + data["members"][0]["document_id"]
        self.assertEqual(self.client.post(doc + "/reindex", headers=ALICE).status_code, 200)
        stale = monitor()["collections"]
        for key in ("stale_pins", "without_ready"):
            self.assertEqual(stale[key], before["collections"][key] + 1)
        data.update(archived=True, members=[])
        self.assertEqual(self.client.put(path, headers=ALICE, json=data).status_code, 200)
        self.assertEqual(monitor()["collections"]["archived"], stale["archived"] + 1)

    def test_assignment(self):
        path, data = self.assignment()
        for user in (ALICE, BOB):
            rows = self.client.get(BASE + "/agents", headers=user).json["user"]
            for row in rows:
                if row["id"] in ("cfw", "fleat"):
                    self.assertEqual(
                        row["available_sources"], ["knowledge"] if user == ALICE else []
                    )
        data["assignments"] = {}
        self.assertEqual(self.client.put(path, json=data, headers=ALICE).json["assignments"], {})

    def session(self, agent="cfw", user=ALICE):
        result = self.client.post(BASE + "/sessions", headers=user, json={"agent_id": agent})
        self.assertEqual(result.status_code, 201, result.text)
        sid = result.json["session_id"]
        self.addCleanup(self.client.delete, BASE + "/sessions/" + sid, headers=user)
        return sid

    def ask(self, sid, user=ALICE):
        return self.client.post(
            BASE + "/chat",
            headers=user,
            json={"session_id": sid, "message": "Orchid release handbook", "use_documents": True},
        )

    def test_isolation_and_revoke(self):
        from langchain_core.messages import AIMessage

        path, data = self.assignment()
        invoke = self.factory.return_value.invoke
        invoke.return_value = AIMessage(
            content="Orchid release [1].", usage_metadata=test_ai_chat.USAGE
        )
        for route in ("/agents", "/agents/management"):
            profiles = self.client.get(BASE + route, headers=ALICE).json["user"]
            project = next(p for p in profiles if p["id"] == "cfw")
            self.assertEqual(project["available_sources"], ["knowledge"])
            self.assertEqual(project.get("profile", {}).get("documents", []), [])
        sid = self.session()
        reply = self.ask(sid)
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(
            reply.json["citations"][0]["document_id"], data["members"][0]["document_id"]
        )
        other = self.session(user=BOB)
        self.assertEqual(self.ask(other, BOB).json["citations"], [])
        version = data["assignments"].pop("cfw")
        self.assertEqual(self.client.put(path, json=data, headers=ALICE).status_code, 200)
        self.assertEqual(self.ask(sid).status_code, 403)
        for url in ("/sessions/" + sid, "/workflows/" + reply.json["workflow_id"]):
            self.assertEqual(self.client.get(BASE + url, headers=ALICE).status_code, 403)
        self.assertEqual(self.ask(self.session()).json["citations"], [])
        invoke.assert_called_once()
        self.assertTrue(self.ask(self.session("fleat")).json["citations"])
        self.assertEqual(
            self.client.put(
                path,
                headers=ALICE,
                json={**data, "revision": 3, "assignments": {"general": version}},
            ).status_code,
            403,
        )

    def test_collection_plan(self):
        from langchain_core.messages import AIMessage

        from services.ai_agent.rag.retrieve import MISSING

        path, data = self.assignment()
        invoke = self.factory.return_value.invoke
        invoke.return_value = AIMessage(content="Orchid [1].", usage_metadata=test_ai_chat.USAGE)

        def ask(message):
            return self.client.post(
                BASE + "/chat",
                headers=ALICE,
                json={"session_id": self.session(), "message": message},
            )

        result = ask("/research Orchid release handbook")
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(
            result.json["citations"][0]["document_id"], data["members"][0]["document_id"]
        )
        data.update(assignments={})
        self.assertEqual(self.client.put(path, json=data, headers=ALICE).status_code, 200)
        self.assertEqual(ask("Check health now in my collections").json["answer"], MISSING)
        invoke.assert_called_once()

    def test_reviewer_rejects_incorrect_collection_source(self):
        from langchain_core.messages import AIMessage

        from services.ai_agent.rag import retrieve

        self.assignment()
        self.factory.return_value.invoke.return_value = AIMessage(
            content="Orchid release [1].", usage_metadata=test_ai_chat.USAGE
        )
        original = retrieve.search

        def incorrect_source(*args, **kwargs):
            hits = original(*args, **kwargs)
            for hit in hits:
                hit["citation"]["source"] = "wrong.txt"
            return hits

        with patch.object(retrieve, "search", side_effect=incorrect_source):
            reply = self.ask(self.session())
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(reply.json["answer"], retrieve.MISSING)
        self.assertEqual(reply.json["citations"], [])

    def test_revoked_before_delivery(self):
        from langchain_core.messages import AIMessage

        path, data = self.assignment()
        sid = self.session()

        def revoke(*args, **kwargs):
            result = self.client.put(path, headers=ALICE, json={**data, "archived": True})
            self.assertEqual(result.status_code, 200)
            return AIMessage(content="Orchid release [1].", usage_metadata=test_ai_chat.USAGE)

        self.factory.return_value.invoke.side_effect = revoke
        self.assertEqual(self.ask(sid).status_code, 403)
        self.assertEqual(self.client.get(BASE + "/sessions/" + sid, headers=ALICE).status_code, 403)

    def test_reindex_and_denials(self):
        from app import app

        path, data = self.assignment()
        sid = self.session()
        bad = {**data, "assignments": {"cfw": "0" * 64}}
        self.assertEqual(self.client.put(path, json=bad, headers=ALICE).status_code, 403)
        app.config["AI_AGENT_ADMINS"] = ""
        self.assertEqual(self.client.put(path, json=data, headers=ALICE).status_code, 403)
        self.assertEqual(self.ask(sid).status_code, 403)
        app.config["AI_AGENT_ADMINS"] = "alice"
        doc = BASE + "/documents/" + data["members"][0]["document_id"]
        self.assertEqual(self.client.post(doc + "/reindex", headers=ALICE).json["revision"], 2)
        self.assertEqual(self.ask(sid).status_code, 403)
        self.assertEqual(self.ask(self.session()).json["citations"], [])
        self.factory.return_value.invoke.assert_not_called()

    def test_independent_profile_and_deployment_boundary(self):
        import json

        from app import app
        from services.ai_agent.agents.registry import CFW

        path, data = self.assignment()
        pin = data["members"][0]
        doc_url = BASE + "/documents"
        docs = self.client.get(doc_url, headers=ALICE).json["items"]
        doc = next(d for d in docs if d["document_id"] == pin["document_id"])
        self.assertEqual(set(doc["project_ids"]), {"cfw", "fleat"})
        sid = self.session()
        app.config["AI_USER_AGENTS"] = json.dumps([CFW.model_dump(mode="json")])
        self.assertEqual(self.ask(sid).status_code, 403)
        self.assertEqual(self.client.put(path, json=data, headers=ALICE).status_code, 403)
        self.assertEqual(self.ask(self.session()).json["citations"], [])
        self.factory.return_value.invoke.assert_not_called()
