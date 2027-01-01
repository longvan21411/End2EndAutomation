import os
import unittest
from email.message import Message
from pathlib import Path
from unittest.mock import patch

from app import app
from services.ai_agent.rag import url_fetch
from services.ai_agent.storage import research_urls
from tests import test_ai_chat
from tests.test_ai_agent import BASE
from tests.test_ai_chat import ALICE, BOB

ROOT = "https://docs.example.org/manual/"
URL = ROOT + "guide.html"
API = BASE + "/research/urls/"


class Policy(unittest.TestCase):
    def test_roots(self):
        with patch.object(research_urls, "fetch") as fetch:
            for url in [
                ROOT + "../other",
                ROOT + "%2e%2e/other",
                ROOT + "page?token=secret",
                ROOT + "x#anchor",
                ROOT.replace("https", "http"),
                ROOT.replace("manual/", "manual2/"),
                ROOT.replace("docs", "user@docs"),
                ROOT.replace(".org", ".org.invalid"),
            ]:
                with self.assertRaises(research_urls.Denied):
                    research_urls.download(url, ROOT)
            fetch.assert_not_called()
            research_urls.download(ROOT + "file.pdf", ROOT)
            fetch.assert_called_once_with(ROOT + "file.pdf", "pdf")

    def test_public_addresses_only(self):
        with (
            patch.object(
                url_fetch.socket,
                "getaddrinfo",
                return_value=[
                    (2, 1, 6, "", ("93.184.216.34", 443)),
                    (2, 1, 6, "", ("127.0.0.1", 443)),
                ],
            ),
            patch.object(url_fetch.socket, "socket") as connect,
            self.assertRaises(ValueError),
        ):
            url_fetch.PublicHTTPS("docs.example.org").connect()
        connect.assert_not_called()

    def test_response_limits(self):
        with patch.object(url_fetch, "PublicHTTPS") as connection:
            response = connection.return_value.getresponse.return_value.__enter__.return_value
            response.headers = Message()
            response.headers["Content-Type"] = "text/html"
            response.getheader.side_effect = response.headers.get
            response.status = 302
            with self.assertRaises(ValueError):
                url_fetch.fetch(URL, "html")
            connection.assert_called_once()
            connection.return_value.request.assert_called_once()
            response.status = 200
            with self.assertRaises(ValueError):
                url_fetch.fetch(URL, "pdf")
            response.read.return_value = b"x" * (url_fetch.LIMIT + 1)
            with self.assertRaises(ValueError):
                url_fetch.fetch(URL, "html")
            response.read.return_value = b"page"
            self.assertEqual(url_fetch.fetch(URL, "html"), b"page")


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh")
class Imports(unittest.TestCase):
    def setUp(self):
        test_ai_chat.ChatTests.setUp(self)
        app.config["AI_RESEARCH_URL_ROOTS"] = ROOT
        self.fetch = self.enterContext(
            patch.object(
                research_urls,
                "fetch",
                return_value=b"<head>title</head><p>Orchid public guide</p><script>code</script>",
            )
        )

    def preview(self, expected="Orchid public guide"):
        result = self.client.post(API + "preview", headers=ALICE, json={"url": URL})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json["excerpt"], expected)
        return {"preview_id": result.json["preview_id"]}

    def confirm(self, data, user=ALICE):
        return self.client.post(API + "import", headers=user, json=data)

    def test_discovery(self):
        self.fetch.return_value = b"""
            <a href="./intro.md#top">Intro</a><a href="intro.md">Copy</a>
            <a href="../outside.pdf">Outside</a><a href="guide.html#home">Self</a>
            <a href="https://other.example.org/page">Remote</a>
            <a href="file.zip">Unsupported</a><a href="private?key=abc">Query</a>
            <a href="/manual/sub/page">Page</a>"""
        result = self.client.post(API + "discover", headers=ALICE, json={"url": URL})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(
            result.json,
            {
                "limited": False,
                "items": [
                    {"kind": "md", "url": ROOT + "intro.md"},
                    {"kind": "html", "url": ROOT + "sub/page"},
                ],
            },
        )
        self.fetch.assert_called_once_with(URL, "html")
        for url, code in [(ROOT + "file.pdf", 400), ("https://other.example.org/", 403)]:
            result = self.client.post(API + "discover", headers=ALICE, json={"url": url})
            self.assertEqual(result.status_code, code)
        self.fetch.assert_called_once()

    def test_discovery_limits(self):
        self.fetch.return_value = b"".join(
            f'<a href="{i}.pdf">PDF</a>'.encode() for i in range(300)
        )
        result = self.client.post(API + "discover", headers=ALICE, json={"url": URL})
        self.assertTrue(result.json["limited"])
        self.assertEqual(len(result.json["items"]), 50)
        self.fetch.assert_called_once()

    def test_duplicate_scope_and_revision(self):
        first = self.confirm(self.preview()).json
        path = BASE + "/documents/" + first["document_id"]
        self.addCleanup(self.client.delete, path, headers=ALICE)
        other = {"url": ROOT + "copy.html"}

        def plan(user):
            return self.client.post(API + "preview", headers=user, json=other).json

        self.assertEqual(plan(BOB)["action"], "create")
        duplicate = plan(ALICE)
        self.assertEqual(duplicate["action"], "reuse")
        self.assertEqual(duplicate["duplicate"]["source"], URL)
        self.assertEqual(self.client.post(path + "/reindex", headers=ALICE).status_code, 200)
        self.assertEqual(self.confirm({"preview_id": duplicate["preview_id"]}).status_code, 409)
        updated = plan(ALICE)
        self.assertEqual(updated["duplicate"]["revision"], 2)
        reused = self.confirm({"preview_id": updated["preview_id"]}).json
        self.assertTrue(reused["duplicate"])
        self.assertEqual(reused["document_id"], first["document_id"])
        self.assertEqual(reused["revision"], 2)

    def test_lifecycle(self):
        token = self.preview()
        docs = BASE + "/documents"
        self.assertNotIn(
            URL, [d["source"] for d in self.client.get(docs, headers=ALICE).json["items"]]
        )
        self.assertEqual(self.confirm(token, BOB).status_code, 409)
        self.fetch.assert_called_once()
        result = self.confirm(token)
        self.assertEqual(result.status_code, 201, result.text)
        path = docs + "/" + result.json["document_id"]
        self.addCleanup(self.client.delete, path, headers=ALICE)
        self.assertEqual(result.json["source"], URL)
        self.assertEqual(self.client.get(path, headers=BOB).status_code, 404)
        self.assertEqual(self.confirm(token).status_code, 409)
        unchanged = self.client.post(API + "preview", headers=ALICE, json={"url": URL}).json
        self.assertEqual(unchanged["action"], "unchanged")
        self.assertTrue(self.confirm({"preview_id": unchanged["preview_id"]}).json["duplicate"])
        token = self.preview()
        self.assertEqual(self.client.post(path + "/reindex", headers=ALICE).status_code, 200)
        self.assertEqual(self.confirm(token).status_code, 409)
        self.fetch.return_value = b"<p>Orchid public guide version three</p>"
        replace = self.client.post(API + "preview", headers=ALICE, json={"url": URL}).json
        self.assertEqual(replace["action"], "replace")
        self.assertEqual(replace["revision"], 2)
        files = Path(os.environ["AI_ORIGINALS_DIR"])
        did = result.json["document_id"]
        self.assertTrue((files / f"{did}.2").exists())
        self.assertEqual(self.confirm({"preview_id": replace["preview_id"]}).json["revision"], 3)
        self.assertFalse((files / f"{did}.2").exists())
        self.assertEqual((files / f"{did}.3").read_bytes(), self.fetch.return_value)
        hits = self.client.post(
            BASE + "/search",
            headers=ALICE,
            json={"query": "Orchid public guide version three", "top_k": 1},
        )
        self.assertEqual(hits.json["matches"][0]["citation"]["source"], URL)

    def test_sync(self):
        from services.ai_agent.sync_research import run_due

        def health(user=ALICE):
            return self.client.get(BASE + "/research/monitoring", headers=user).json["sync"]

        baseline, other = health(), health(BOB)
        doc = self.confirm(self.preview()).json
        path = BASE + "/documents/" + doc["document_id"]
        self.addCleanup(self.client.delete, path, headers=ALICE)
        url = BASE + "/research/sync/" + doc["document_id"]

        def queue(enabled, revision=1, user=ALICE):
            return self.client.put(
                url, headers=user, json={"auto_update": enabled, "revision": revision}
            ).status_code

        self.assertFalse(doc["sync"]["auto_update"])
        self.assertEqual(health()["imports"], baseline["imports"] + 1)
        self.assertEqual(health()["due"], baseline["due"])
        self.assertEqual(health(BOB), other)
        self.assertEqual(queue(True, user=BOB), 404)
        self.assertEqual(queue(False), 200)
        self.assertEqual(health()["due"], baseline["due"] + 1)
        self.fetch.return_value = b"<p>Changed orchid release</p>"
        self.assertEqual(run_due(app), {"changed": 1})
        self.assertEqual(run_due(app), {})
        self.assertEqual(queue(True), 200)
        self.assertEqual(run_due(app), {"updated": 1})
        self.assertEqual(queue(True), 409)
        self.assertEqual(queue(False, 2), 200)
        self.fetch.side_effect = research_urls.FetchError
        self.assertEqual(run_due(app), {"retry": 1})
        self.assertEqual(health()["retry"], baseline["retry"] + 1)
        self.assertIsNotNone(health()["last_check"])
        self.assertEqual(self.client.get(path, headers=ALICE).json["revision"], 2)
        self.assertEqual(queue(False, 2), 200)
        self.fetch.side_effect = research_urls.Denied
        self.assertEqual(run_due(app), {"withdrawn": 1})
        self.assertEqual(health(), baseline)
        self.assertEqual(self.client.get(path, headers=ALICE).status_code, 404)

    def test_changes(self):
        token = self.preview()
        app.config["AI_RESEARCH_URL_ROOTS"] = ""
        self.assertEqual(self.confirm(token).status_code, 403)
        self.fetch.assert_called_once()
        app.config["AI_RESEARCH_URL_ROOTS"] = ROOT
        self.fetch.return_value = b"<p>different</p>"
        self.assertEqual(self.confirm(token).status_code, 409)
        self.fetch.return_value = b"<script>empty</script>"
        self.assertEqual(
            self.client.post(API + "preview", headers=ALICE, json={"url": URL}).status_code, 400
        )
