import json
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from app import app
from services.ai_agent.storage import sharepoint
from tests import test_ai_chat
from tests.test_ai_agent import BASE
from tests.test_ai_chat import ALICE, BOB

API = BASE + "/research/sharepoint/"
LIBRARY = "https://example.sharepoint.com/sites/demo/Shared Documents"
CONFIG = {
    "AI_SHAREPOINT_LIBRARY": LIBRARY,
    "AI_SHAREPOINT_TOKENS": json.dumps({"alice": str(uuid4())}),
}


class Policy(unittest.TestCase):
    def test_configuration(self):
        for library in [
            "https://example.org/sites/demo/library",
            LIBRARY + "/sub",
            LIBRARY + "/..",
        ]:
            self.assertIsNone(
                sharepoint.grant({**CONFIG, "AI_SHAREPOINT_LIBRARY": library}, "alice")
            )
        self.assertIsNone(
            sharepoint.grant({**CONFIG, "AI_SHAREPOINT_TOKENS": '{"alice":"x","bob":"x"}'}, "alice")
        )

    def test_download(self):
        connector = sharepoint.grant(CONFIG, "alice")
        with patch.object(sharepoint.url_fetch, "PublicHTTPS") as client:
            response = client.return_value.getresponse.return_value.__enter__.return_value
            for status, error in [
                (403, sharepoint.Denied),
                (302, sharepoint.Unavailable),
                (401, sharepoint.Unavailable),
            ]:
                response.status = status
                with self.assertRaises(error):
                    connector.read(connector.base + "Guide.txt")
            response.read.assert_not_called()
            response.status = 200
            response.headers.get_content_type.return_value = "text/plain"
            response.getheader.side_effect = {"Content-Length": "3"}.get
            response.read.return_value = b"abc"
            self.assertEqual(connector.read(connector.base + "My%20Guide.txt"), b"abc")
            self.assertEqual(
                client.return_value.request.call_args.args[1],
                "/sites/demo/_api/web/GetFileByServerRelativePath("
                "decodedUrl='/sites/demo/Shared%20Documents/My%20Guide.txt')/$value",
            )
            response.read.return_value = b"ab"
            with self.assertRaises(sharepoint.Unavailable):
                connector.read(connector.base + "Guide.txt")


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh")
class Imports(unittest.TestCase):
    def setUp(self):
        test_ai_chat.ChatTests.setUp(self)
        app.config.update(CONFIG)
        self.fetch = self.enterContext(
            patch.object(sharepoint, "download", return_value=b"Orchid file procedures")
        )

    def preview(self, path="Team/My Guide.txt", user=ALICE):
        return self.client.post(API + "preview", headers=user, json={"path": path})

    def confirm(self, preview):
        return self.client.post(
            API + "import", headers=ALICE, json={"preview_id": preview.json["preview_id"]}
        )

    def test_import(self):
        preview = self.preview()
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertIn("Orchid file procedures", preview.json["excerpt"])
        result = self.confirm(preview)
        self.assertEqual(result.status_code, 201, result.text)
        path = BASE + "/documents/" + result.json["document_id"]
        self.addCleanup(self.client.delete, path, headers=ALICE)
        self.assertEqual(
            result.json["source"], LIBRARY.replace(" ", "%20") + "/Team/My%20Guide.txt"
        )
        self.assertEqual(self.client.get(path, headers=BOB).status_code, 404)
        self.assertEqual(self.confirm(preview).status_code, 409)
        self.assertEqual(self.fetch.call_count, 2)

    def test_grant_removed(self):
        from services.ai_agent.sync_research import run_due

        doc = self.confirm(self.preview()).json
        path = BASE + "/documents/" + doc["document_id"]
        self.addCleanup(self.client.delete, path, headers=ALICE)
        url = BASE + "/research/sync/" + doc["document_id"]
        for config, outcome in [("", "retry"), ("{}", "withdrawn")]:
            app.config["AI_SHAREPOINT_TOKENS"] = config
            self.assertEqual(
                self.client.put(
                    url, headers=ALICE, json={"auto_update": False, "revision": 1}
                ).status_code,
                200,
            )
            self.assertEqual(run_due(app), {outcome: 1})
        self.assertEqual(self.client.get(path, headers=ALICE).status_code, 404)

    def test_changed(self):
        preview = self.preview()
        self.fetch.return_value = b"changed"
        self.assertEqual(self.confirm(preview).status_code, 409)
        preview = self.preview()
        self.fetch.side_effect = sharepoint.Denied
        self.assertEqual(self.confirm(preview).status_code, 403)
        app.config["AI_SHAREPOINT_LIBRARY"] = "https://other.sharepoint.com/sites/demo/library"
        self.assertEqual(self.confirm(preview).status_code, 403)
        self.assertEqual(self.fetch.call_count, 4)

    def test_scope(self):
        self.assertEqual(self.preview(user=BOB).status_code, 403)
        for path in [
            "../outside.txt",
            "%2e%2e/file.txt",
            "/file.txt",
            "https://other.example/file.txt",
        ]:
            self.assertEqual(self.preview(path).status_code, 403)
        self.assertEqual(self.preview("file.exe").status_code, 400)
        self.fetch.assert_not_called()
