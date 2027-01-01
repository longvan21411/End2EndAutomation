"""Private search, review scope and export contract."""

import io
import os
import unittest
from zipfile import ZipFile

from defusedxml.ElementTree import fromstring
from pypdf import PdfReader

from tests.test_ai_chat import ALICE, BOB
from tests.test_requirement_conflicts import ROOT
from tests.test_requirement_specifications import Specification


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh")
class Integration(Specification, unittest.TestCase):
    def test_snapshot(self):
        self.start()
        query = {"profile_revision": 1, "kind": "drafts", "query": "200 ms"}
        self.assertEqual(len(self.post("/workspace", query)["items"]), 1)
        self.assertFalse(self.post("/workspace", query, 200, BOB)["items"])
        self.assertEqual(
            len(
                self.post("/workspace", {**query, "kind": "specifications", "query": ""}, 200, BOB)[
                    "items"
                ]
            ),
            1,
        )
        review = self.post("/reviews", self.approve, 200, BOB)
        inbox = self.post("/workspace", {**query, "kind": "reviews", "query": ""}, 200, BOB)
        self.assertEqual(inbox["items"][0]["record_id"], review["record_id"])
        self.assertEqual(inbox["items"][0]["packet"], self.ref["packet"])
        self.edit()
        data = {"profile_revision": 1, "members": self.members, "format": "json"}
        self.post("/export", data, 409)
        self.members[0]["revision"] = 2
        self.post("/export", data, 404, BOB)
        for fmt in ("json", "xlsx", "pdf", "md"):
            r = self.client.post(ROOT + "/export", json={**data, "format": fmt}, headers=ALICE)
            self.assertEqual(r.status_code, 200)
            self.assertIn("no-store", r.headers["Cache-Control"])
            self.assertIn("requirements." + fmt, r.headers["Content-Disposition"])
            if fmt == "xlsx":
                with ZipFile(io.BytesIO(r.data)) as z:
                    for file in z.namelist():
                        fromstring(z.read(file))
                    text = z.read("xl/worksheets/sheet1.xml").decode()
            elif fmt == "pdf":
                text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(r.data)).pages)
            else:
                text = r.text
            self.assertIn("300 ms", text)
            self.assertIn("source_id", text)
        self.configure(grant=False)
        self.addCleanup(self.configure)
        self.post("/export", data, 403)

    def test_formula_and_page(self):
        pins = self.seed([f"The server shall save item {i}." for i in range(11)])
        first = self.post("/workspace", {"kind": "drafts"})
        self.assertTrue(first["more"])
        self.assertEqual(len(self.post("/workspace", {"kind": "drafts", "page": 1})["items"]), 1)
        rid = pins[0]["requirement_id"]
        formula = '=HYPERLINK("https://example.invalid","click") <img onerror=alert(1)>'
        r = self.client.put(
            ROOT + "/drafts/" + rid,
            headers={**ALICE, "Idempotency-Key": "formula-edit"},
            json={"expected_revision": 1, "wording": formula},
        )
        self.assertEqual(r.status_code, 200, r.text)
        body = {"members": [{"requirement_id": rid, "revision": 2}], "format": "xlsx"}
        data = self.client.post(ROOT + "/export", json=body, headers=ALICE).data
        with ZipFile(io.BytesIO(data)) as z:
            sheet = z.read("xl/worksheets/sheet1.xml").decode()
            self.assertNotIn("<f>", sheet)
            self.assertIn('t="inlineStr"', sheet)
            self.assertIn("&lt;img", sheet)
            self.assertIn("=HYPERLINK", sheet)
