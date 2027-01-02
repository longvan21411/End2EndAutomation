"""Phase 23 local corpus v2. Run only against the disposable RAG runner."""

import hashlib
import json
import os
import resource
import unittest
from collections import Counter
from time import perf_counter
from unittest.mock import patch

from app import app
from services.ai_agent.storage import chat, database, kb_jobs, research_urls
from tests import test_ai_chat
from tests.test_ai_agent import BASE
from tests.test_ai_chat import ALICE, BOB

ROOT = "https://portal.example.org/docs/"
OTHER = "https://manual.example.net/manual/"
SEED = ROOT + "landing-page/doc-landing-page/"
INDEX = "https://portal.example.org/sitemap.xml"
# Stable labels independent of discovery order. Paths 0 and 1 are a deliberate duplicate.
PATHS = ("catalog", "catalog-copy", "templates", "techdocs") + tuple(
    f"guide/{n:04}" for n in range(4, 1499)
)
EXPECTED = (SEED, *(ROOT + p for p in PATHS))
CHANGED = (*EXPECTED[:-1], ROOT + "releases")
QUERIES = {
    "Quartz catalog calibration": ROOT + "catalog",
    "Cobalt template scaffold": ROOT + "templates",
}
REVISIONS = {ROOT + p: 1 for p in ("catalog", "templates", "techdocs")}


def sitemap(urls):
    return ("<urlset>" + "".join(f"<url><loc>{u}</loc></url>" for u in urls) + "</urlset>").encode()


def corpus():
    """Twenty broad branches with a spine reaching depth ten and links back to the seed."""
    children = {u: [] for u in EXPECTED}
    children[SEED].extend(EXPECTED[1:21])
    for n, url in enumerate(EXPECTED[21:]):
        children[EXPECTED[1 + n % 20]].append(url)
    for i in range(22, 30):
        children[EXPECTED[i - 20]].remove(EXPECTED[i])
        children[EXPECTED[i - 1]].append(EXPECTED[i])
    pages = {}
    for n, (url, links) in enumerate(children.items()):
        title = {
            1: "Quartz catalog calibration",
            2: "Quartz catalog calibration",
            3: "Cobalt template scaffold",
            4: "Amber TechDocs publishing",
        }.get(n, f"Guide {n}")
        pages[url] = (
            f"<h1>{title}</h1>"
            + "".join(f'<a href="{link}">Guide</a>' for link in links + [SEED, SEED])
        ).encode()
    # Duplicate bodies without dropping either branch from discovery.
    pages[EXPECTED[1]] = pages[EXPECTED[2]] = pages[EXPECTED[1]] + pages[EXPECTED[2]]
    pages[SEED] += (
        b'<a href="/docs/next/private">Next</a><a href="/blog/">Outside</a>'
        b'<a href="https://manual.example.net/manual/">Other</a>'
        b'<a rel="nofollow" href="private">No</a>'
    )
    pages[OTHER] = b"<h1>Separate manual</h1>"
    pages[INDEX] = b"<!DOCTYPE x><urlset/>"
    return pages


@unittest.skipUnless(
    os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh website-crawl-scale"
)
class WebsiteScale(unittest.TestCase):
    setUp = test_ai_chat.ChatTests.setUp

    def test_inventory(self):
        fixture = corpus()
        digest = hashlib.sha256(b"".join(fixture.values())).hexdigest()
        self.assertEqual(digest, "7b15b5fe0af385ab0d1084714de2c212f58c035a67230189556182b939d4bcdc")
        self.assertEqual(len(set(EXPECTED)), 1500)
        self.enterContext(
            patch.dict(
                app.config,
                AI_KB_WEBSITE="1",
                AI_RESEARCH_URL_ROOTS=ROOT + "," + OTHER,
                AI_KB_INDEX_URLS=INDEX,
            )
        )
        calls = []

        def publisher(url, kind):
            calls.append(url)
            if url == OTHER + "denied":
                raise research_urls.Denied
            return fixture[url]

        self.enterContext(patch.object(research_urls, "fetch", side_effect=publisher))

        def post(path, body, key=""):
            response = self.client.post(path, headers={**ALICE, "Idempotency-Key": key}, json=body)
            self.assertIn(response.status_code, (200, 201, 202), response.text)
            return response.json

        def source(url):
            return (
                BASE
                + "/website-crawl/sources/"
                + post(BASE + "/website-crawl/sources", {"name": "Scale v2", "url": url})["id"]
            )

        path = source(SEED)
        body = {
            "expected_revision": 1,
            "directory": ROOT,
            "exclude": [ROOT + "next/"],
            "authorize": True,
            "max_pages": 1500,
            "max_depth": 10,
            "seconds": 3600,
            "method": "links",
        }
        job = post(path + "/discover", body, "scale")["status_url"]
        self.assertEqual(self.client.get(job + "/inventory", headers=BOB).status_code, 404)
        ticks = []
        with database.connect(app.config["AI_DATABASE"]) as db, app.app_context():

            def tick():
                # Advance the publisher clock. Do not bypass reservations.
                db.execute(
                    "UPDATE ai_kb_host_clock SET next_read=now() WHERE host='portal.example.org'"
                )
                start = perf_counter()
                self.assertTrue(kb_jobs.run_one(app.config))
                return (perf_counter() - start) * 1000

            def interrupt():
                claimed = kb_jobs.claim(db)
                self.assertIsNotNone(claimed)
                db.execute(
                    "UPDATE ai_kb_url_jobs SET lease_until=now() WHERE job_id=%s",
                    (claimed["job_id"],),
                )
                with self.assertRaises(chat.Conflict):
                    kb_jobs.execute(db, app.config, claimed)

            started = perf_counter()
            for i in range(len(EXPECTED)):
                if i == 20:
                    interrupt()
                ticks.append(tick())
                if (i + 1) % 250 == 0:
                    print("Discovery checkpoints", i + 1, flush=True)
            duration = perf_counter() - started
            result = self.client.get(job, headers=ALICE).json
            self.assertEqual(result["stage"], "ready")
            self.assertEqual(result["counts"], {"eligible": 1500})
            self.assertEqual(result["charged_bytes"], sum(len(fixture[u]) for u in EXPECTED))
            self.assertEqual(Counter(calls), Counter(EXPECTED))
            rows = []
            cursor = None
            while True:
                query = {"limit": 100}
                if cursor:
                    query["cursor"] = cursor
                page = self.client.get(job + "/inventory", headers=ALICE, query_string=query).json
                rows.extend(page["items"])
                cursor = page["next_cursor"]
                if not cursor:
                    break
            self.assertEqual(Counter(r["url"] for r in rows), Counter(EXPECTED))
            self.assertEqual(max(r["depth"] for r in rows), 10)
            self.assertFalse(self.client.get(path + "/pages", headers=ALICE).json["items"])
            selected = [r["position"] for r in rows if r["url"] in EXPECTED[1:5]]
            token = post(job + "/selection", {"positions": selected})["token"]
            confirm = {"positions": selected, "token": token}
            receipt = post(job + "/confirm", confirm, "index")
            indexing = [tick()]
            interrupt()
            indexing.extend(tick() for _ in range(3))
            self.assertEqual(post(job + "/confirm", confirm, "index"), receipt)
            self.assertFalse(kb_jobs.run_one(app.config))
            indexed = self.client.get(receipt["status_url"], headers=ALICE).json
            self.assertEqual(indexed["counts"], {"imported": 3, "duplicate_content": 1})
            owner = chat.principal(db, "alice")
            revisions = db.execute(
                """SELECT source,revision FROM ai_documents
                WHERE owner_id=%s AND status='ready'""",
                (owner,),
            ).fetchall()
            self.assertEqual({r["source"]: r["revision"] for r in revisions}, REVISIONS)
            for q, url in QUERIES.items():
                query = {"query": q, "top_k": 1}
                hits = self.client.post(BASE + "/search", headers=ALICE, json=query).json["matches"]
                self.assertEqual(hits[0]["citation"]["source"], url)
                self.assertFalse(
                    self.client.post(BASE + "/search", headers=BOB, json=query).json["matches"]
                )
            metadata = {**body, "method": "sitemap", "indexes": [INDEX]}
            broken = post(path + "/discover", metadata, "broken")["status_url"]
            tick()
            self.assertEqual(self.client.get(broken, headers=ALICE).json["counts"], {"invalid": 1})
            fixture[INDEX] = sitemap(CHANGED)
            for cap, stage in [(1500, "ready"), (100, "partial")]:
                changed = post(
                    path + "/discover", {**metadata, "max_pages": cap}, f"revision-{cap}"
                )["status_url"]
                tick()
                snapshot = self.client.get(changed, headers=ALICE).json
                self.assertEqual(snapshot["stage"], stage)
                inventory = db.execute(
                    """SELECT url FROM ai_kb_inventory WHERE job_id=%s
                    AND outcome='eligible' ORDER BY position""",
                    (snapshot["job_id"],),
                ).fetchall()
                self.assertEqual(tuple(i["url"] for i in inventory), CHANGED[:cap])
            second = source(OTHER + "denied")
            denied = post(
                second + "/discover", {**body, "directory": OTHER, "exclude": []}, "denied"
            )["status_url"]
            tick()
            self.assertEqual(
                self.client.get(denied, headers=ALICE).json["error_code"], "access_denied"
            )
            pending = post(path + "/discover", body, "cancel")["status_url"]
            before = perf_counter()
            self.assertEqual(
                self.client.post(pending + "/cancel", headers=ALICE).json["state"], "cancelled"
            )
            cancel = (perf_counter() - before) * 1000
            self.assertFalse(kb_jobs.run_one(app.config))
            self.assertEqual(calls[1500:], list(EXPECTED[1:5]) + [INDEX] * 3 + [OTHER + "denied"])
            ticks.sort()
            print(
                "WEBSITE_CRAWL_V2",
                json.dumps(
                    {
                        "sha256": digest,
                        "seconds": duration,
                        "pages_per_second": 1500 / duration,
                        "p50_ms": ticks[749],
                        "p95_ms": ticks[1424],
                        "index_ms": indexing,
                        "cancel_ms": cancel,
                        "bytes": result["charged_bytes"],
                        "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                        "reads": result["reads"],
                    }
                ),
                flush=True,
            )
