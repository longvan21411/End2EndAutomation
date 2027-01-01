import json
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from app import app
from services.ai_agent.storage import confluence
from tests import test_ai_chat
from tests.test_ai_agent import BASE
from tests.test_ai_chat import ALICE, BOB

API = BASE + "/research/confluence/"
SITE = "https://example.atlassian.net"
CONFIG = {
    "AI_CONFLUENCE_SITE": SITE,
    "AI_CONFLUENCE_CLOUD_ID": str(uuid4()),
    "AI_CONFLUENCE_SPACES": "42",
    "AI_CONFLUENCE_TOKENS": json.dumps({"alice": str(uuid4())}),
}


class Policy(unittest.TestCase):
    def test_invalid_settings(self):
        for setting in (
            {"AI_CONFLUENCE_SITE": "https://other.example.org"},
            {"AI_CONFLUENCE_TOKENS": '{"alice":"shared","bob":"shared"}'},
            {"AI_CONFLUENCE_CLOUD_ID": "wrong"},
            {"AI_CONFLUENCE_SPACES": ""},
        ):
            self.assertIsNone(confluence.grant({**CONFIG, **setting}, "alice"))

    def test_denial_and_redirect(self):
        with patch.object(confluence.url_fetch, "PublicHTTPS") as connection:
            response = connection.return_value.getresponse.return_value.__enter__.return_value
            for status, exc in [
                (403, confluence.Denied),
                (302, confluence.Unavailable),
                (401, confluence.Unavailable),
            ]:
                response.status = status
                with self.assertRaises(exc):
                    confluence.grant(CONFIG, "alice").read("123")
            response.read.assert_not_called()


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh")
class Pages(unittest.TestCase):
    def setUp(self):
        test_ai_chat.ChatTests.setUp(self)
        app.config.update(CONFIG)
        self.fetch = self.enterContext(patch.object(confluence, "request_page"))
        self.page = {
            "id": "123",
            "spaceId": "42",
            "status": "current",
            "title": "Orchid wiki",
            "_links": {"base": SITE + "/wiki"},
            "version": {"number": 7},
            "body": {"storage": {"value": "<p>Offline manual</p>"}},
        }
        self.fetch.return_value = self.page

    def preview(self, user=ALICE):
        return self.client.post(API + "preview", headers=user, json={"page_id": "123"})

    def confirm(self, preview):
        return self.client.post(
            API + "import", headers=ALICE, json={"preview_id": preview.json["preview_id"]}
        )

    def test_import(self):
        self.assertEqual(self.preview(BOB).status_code, 403)
        self.fetch.assert_not_called()
        preview = self.preview()
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertIn("Offline manual", preview.json["excerpt"])
        result = self.confirm(preview)
        self.assertEqual(result.status_code, 201, result.text)
        path = BASE + "/documents/" + result.json["document_id"]
        self.addCleanup(self.client.delete, path, headers=ALICE)
        self.assertEqual(result.json["source"], SITE + "/wiki/pages/viewpage.action?pageId=123")
        self.assertEqual(self.client.get(path, headers=BOB).status_code, 404)
        self.assertEqual(self.confirm(preview).status_code, 409)
        self.assertEqual(self.fetch.call_count, 2)

    def test_changed(self):
        preview = self.preview()
        self.page["version"]["number"] = 8
        self.assertEqual(self.confirm(preview).status_code, 409)
        preview = self.preview()
        self.fetch.side_effect = confluence.Denied
        self.assertEqual(self.confirm(preview).status_code, 403)

    def test_scope(self):
        for change in (
            {"spaceId": "43"},
            {"id": "124"},
            {"status": "draft"},
            {"_links": {"base": "https://other.atlassian.net/wiki"}},
        ):
            self.fetch.return_value = {**self.page, **change}
            self.assertEqual(self.preview().status_code, 403)
