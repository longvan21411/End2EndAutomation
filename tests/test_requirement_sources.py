"""Synthetic source fixtures for the disposable Requirement workspace."""

import io
import json
import os
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app import app
from services.ai_agent.agents import registry
from services.ai_agent.rag import ingest
from services.ai_agent.rag import requirement_parser as parser
from services.ai_agent.reconcile_documents import reconcile
from services.ai_agent.storage import requirement_sources as sources
from services.ai_agent.storage.database import connect
from tests import test_ai_chat
from tests.test_ai_agent import BASE
from tests.test_ai_chat import ALICE, BOB
from tests.test_requirement_profile import policy

CLAUSE = "The client shall retain drafts."
ROOT = BASE + "/agents/cfw/requirements/sources"


def pdf(pages=(CLAUSE, None, CLAUSE), encrypted=False):
    writer = PdfWriter()
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    for text in pages:
        page = writer.add_blank_page(width=400, height=400)
        if text:
            page[NameObject("/Resources")] = DictionaryObject(
                {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
            )
            stream = DecodedStreamObject()
            stream.set_data(f"BT /F1 12 Tf 10 100 Td ({text}) Tj ET".encode())
            page[NameObject("/Contents")] = stream
    if encrypted:
        writer.encrypt("fixture")
    data = io.BytesIO()
    writer.write(data)
    return data.getvalue()


def office(kind="docx", extra=None, count=1, compressed=False):
    word = kind == "docx"
    typ = "wordprocessingml.document" if word else "spreadsheetml.sheet"
    main = "word/document.xml" if word else "xl/workbook.xml"
    content = (
        f'<Types xmlns="{parser.TYPES[1:-1]}"><Override PartName="/{main}" '
        f'ContentType="application/vnd.openxmlformats-officedocument.{typ}.main+xml"/></Types>'
    )
    parts = {"[Content_Types].xml": content}
    if word:
        parts[main] = f"""<w:document xmlns:w="{parser.W[1:-1]}"><w:body>
        <w:p><w:r><w:t>หัวข้อ</w:t><w:br w:type="page"/><w:t>{CLAUSE}</w:t></w:r></w:p>
        <w:tbl><w:tr><w:tc><w:p><w:r><w:t>確認</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
        </w:body></w:document>"""
    else:
        sheets = "".join(f'<sheet name="例{i}" r:id="r{i}"/>' for i in range(count))
        parts[main] = (
            f'<workbook xmlns="{parser.X[1:-1]}" xmlns:r="{parser.R[1:-1]}">'
            f"<sheets>{sheets}</sheets></workbook>"
        )
        rels = "".join(
            f'<Relationship Id="r{i}" Target="worksheets/s{i}.xml"/>' for i in range(count)
        )
        parts["xl/_rels/workbook.xml.rels"] = (
            f'<Relationships xmlns="{parser.REL[1:-1]}">{rels}</Relationships>'
        )
        parts["xl/sharedStrings.xml"] = (
            f'<sst xmlns="{parser.X[1:-1]}"><si><t>{CLAUSE}</t></si></sst>'
        )
        for i in range(count):
            parts[f"xl/worksheets/s{i}.xml"] = f"""<worksheet xmlns="{parser.X[1:-1]}">
            <sheetData><row r="1"><c r="A1" t="s"><v>0</v></c>
            <c r="C1"><f>1+1</f><v>999</v></c></row></sheetData>
            <mergeCells><mergeCell ref="A1:B1"/></mergeCells></worksheet>"""
    data = io.BytesIO()
    with ZipFile(data, "w", compression=ZIP_DEFLATED if compressed else 0) as z:
        for path, value in (parts | (extra or {})).items():
            z.writestr(path, value)
    return data.getvalue()


def examples():
    return {
        "txt": ("備考\r\n" + CLAUSE).encode(),
        "md": ("# Policy\n## Drafts\n" + CLAUSE).encode(),
        "pdf": pdf(),
        "docx": office(),
        "xlsx": office("xlsx"),
        "json": json.dumps({"a/b~": [CLAUSE]}).encode(),
    }


class Adapters(unittest.TestCase):
    def test_equivalence(self):
        inputs = examples()
        rows = {kind: parser.parse(kind, data) for kind, data in inputs.items()}
        for kind, blocks in rows.items():
            self.assertIn(CLAUSE, [b["text"] for b in blocks], kind)
            self.assertEqual(blocks, parser.parse(kind, inputs[kind]))
        self.assertEqual(rows["txt"][1]["locator"]["start"], 4)
        self.assertEqual(rows["md"][2]["locator"]["headings"], ["Policy", "Drafts"])
        self.assertEqual([b["locator"]["page"] for b in rows["pdf"]], [1, 2, 3])
        self.assertEqual(rows["pdf"][1]["status"], "unreadable")
        self.assertEqual(rows["docx"][1]["locator"]["page_segment"], 2)
        self.assertEqual(rows["docx"][2]["locator"]["cell"], 1)
        self.assertEqual(rows["docx"][2]["text"], "確認")
        self.assertEqual(
            rows["xlsx"][0]["locator"], {"sheet": "例0", "cell": "A1", "range": "A1:B1"}
        )
        self.assertEqual(rows["xlsx"][1]["status"], "formula_skipped")
        self.assertNotIn("999", str(rows["xlsx"]))
        self.assertEqual(rows["json"][0]["locator"], {"pointer": "/a~1b~0/0", "array_index": 0})

    def test_rejections(self):
        for kind, raw in [
            ("docx", b"PK\x03\x04broken"),
            ("xlsx", office()),
            ("docx", office("xlsx")),
            ("docx", office(extra={"../x.xml": "<x/>"})),
            ("docx", office(extra={"word/vbaProject.bin": b"macro"})),
            ("docx", office(extra={"bad.xml": "<!DOCTYPE x><x/>"})),
            (
                "xlsx",
                office(
                    "xlsx",
                    {
                        "xl/extra.rels": '<Relationships><Relationship TargetMode="External" Target="https://example.org"/></Relationships>'
                    },
                ),
            ),
            ("xlsx", office("xlsx", {"huge.xml": "<x>" + "a" * 100000 + "</x>"}, compressed=True)),
            ("pdf", pdf(encrypted=True)),
            ("pdf", b"bad"),
            ("txt", b"\xff\xfe"),
            ("json", b'{"a":1,"a":2}'),
            ("json", b"[NaN]"),
        ]:
            with self.subTest(kind=kind, size=len(raw)), self.assertRaises(sources.Failed):
                sources.parse("example." + kind, raw)

    def test_bounds(self):
        for kind, at, over in [
            ("txt", b"a" * parser.MAX_TEXT, b"a" * (parser.MAX_TEXT + 1)),
            ("md", b"a\n" * parser.MAX_BLOCKS, b"a\n" * (parser.MAX_BLOCKS + 1)),
            ("json", b"[" * 32 + b"1" + b"]" * 32, b"[" * 33 + b"1" + b"]" * 33),
            ("xlsx", office("xlsx", count=32), office("xlsx", count=33)),
            ("pdf", pdf([None] * 500), pdf([None] * 501)),
            (
                "docx",
                office(extra={"t.xml": "<x>" * 32 + "</x>" * 32}),
                office(extra={"t.xml": "<x>" * 33 + "</x>" * 33}),
            ),
        ]:
            with self.subTest(kind=kind):
                self.assertTrue(parser.parse(kind, at))
                with self.assertRaises(ValueError):
                    parser.parse(kind, over)
        raw = office()
        with ZipFile(io.BytesIO(raw)) as z:
            expanded = sum(i.file_size for i in z.infolist())
        for name, limit in (("MAX_EXPANDED", expanded), ("MAX_PARTS", 2), ("MAX_RATIO", 1)):
            with patch.object(parser, name, limit):
                self.assertTrue(parser.parse("docx", raw))
            with patch.object(parser, name, limit - 1), self.assertRaises(ValueError):
                parser.parse("docx", raw)

    def test_worker_failure(self):
        with (
            patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("parser", 12)),
            self.assertRaises(ingest.Unavailable),
        ):
            sources.parse("a.txt", b"ok")

    def test_cells_and_output_budget(self):
        def sheet(count):
            cells = "".join(f'<c r="A{i}"><v>{i}</v></c>' for i in range(1, count + 1))
            body = f'<worksheet xmlns="{parser.X[1:-1]}"><sheetData>{cells}</sheetData></worksheet>'
            return office("xlsx", {"xl/worksheets/s0.xml": body})

        self.assertEqual(len(parser.parse("xlsx", sheet(10000))), 10000)
        with self.assertRaises(ValueError):
            parser.parse("xlsx", sheet(10001))
        payload = json.dumps(parser.parse("txt", b"test")).encode()
        result = subprocess.CompletedProcess([], 0, payload)
        with patch.object(subprocess, "run", return_value=result) as run:
            with patch.object(parser, "MAX_OUTPUT", len(payload)):
                self.assertTrue(sources.parse("a.txt", b"test"))
            self.assertEqual(run.call_args.kwargs["timeout"], parser.SECONDS + 2)
            with (
                patch.object(parser, "MAX_OUTPUT", len(payload) - 1),
                self.assertRaises(ingest.Unavailable),
            ):
                sources.parse("a.txt", b"test")


@unittest.skipUnless(os.getenv("RUN_AI_RAG") == "1", "use scripts/check-ai-rag.sh")
class Integration(unittest.TestCase):
    def setUp(self):
        test_ai_chat.ChatTests.setUp(self)
        self.configure()
        self.options = ingest.Options.model_validate(app.config["AI_RAG"])

    def configure(self, grant=True):
        profiles = []
        for agent in (registry.CFW, registry.FLEAT):
            profile = agent.model_dump(mode="json")
            if grant:
                profile["skills"]["requirement"] = ["requirement_review"]
            profiles.append(profile)
        app.config["AI_USER_AGENTS"] = json.dumps(profiles)

    def upload(self, name, data, code=201, revision=0, key=None, **extra):
        r = self.client.post(
            ROOT,
            headers={**ALICE, "Idempotency-Key": key or str(uuid4())},
            data={
                "file": (io.BytesIO(data), name),
                "approved": "true",
                "expected_revision": str(revision),
                **extra,
            },
        )
        self.assertEqual(r.status_code, code, r.text[:400])
        if code == 201 and revision == 0:
            self.addCleanup(self.client.delete, ROOT + "/" + r.json["source_id"], headers=ALICE)
        return r.json

    def test_upload(self):
        for kind, content in examples().items():
            with self.subTest(kind=kind):
                name = "requirements." + kind
                row = self.upload(name, content, key=name)
                self.assertEqual(row["content_sha256"], ingest.digest(content))
                self.assertEqual(row["parser_version"], sources.VERSION)
                self.assertEqual(
                    row["status"], "partial" if kind in ("xlsx", "pdf") else "complete"
                )
                self.assertEqual(self.upload(name, content, 200, key=name), row)
                self.assertEqual(self.upload(name, content, 200), row)
                self.assertEqual(self.upload("renamed." + kind, content, 200), row)
                path = ROOT + "/" + row["source_id"]
                result = self.client.get(path, headers=ALICE)
                self.assertEqual(result.headers["Cache-Control"], "no-store")
                matches = [b for b in result.json["items"] if b["wording"] == CLAUSE]
                self.assertTrue(matches)
                self.assertEqual(matches[0]["sha256"], ingest.digest(CLAUSE.encode()))
                self.assertEqual(self.client.get(path + "/1", headers=ALICE).json, result.json)
                self.assertEqual(self.client.get(path, headers=BOB).status_code, 404)
                self.assertEqual(
                    self.client.get(path.replace("cfw", "fleat"), headers=ALICE).status_code, 404
                )
        self.assertEqual(len(self.client.get(ROOT, headers=ALICE).json["items"]), 6)
        self.assertEqual(self.client.get(ROOT, headers=BOB).json["items"], [])
        self.factory.assert_not_called()

    def test_replacement(self):
        head = self.upload("r.md", b"# Policy\nfirst", key="initial")
        path = ROOT + "/" + head["source_id"]
        self.upload("r.md", b"other", 409, key="initial")
        self.upload("r.md", b"other", 409)
        self.upload("r.md", b"\xff", 422, 1)
        with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], -9, b"")):
            self.upload("r.md", b"failed", 503, 1)
        self.assertFalse(ingest.original(self.options, head["source_id"], 2).exists())
        first = self.client.get(path + "?limit=1", headers=ALICE).json
        second = self.client.get(
            path, headers=ALICE, query_string={"cursor": first["next_cursor"]}
        ).json
        self.assertEqual(second["items"][0]["wording"], "first")
        self.assertEqual(self.upload("r.md", b"replacement", 201, 1)["revision"], 2)
        self.assertEqual(
            self.client.get(path + "/1", headers=ALICE).json["items"][1]["wording"], "first"
        )
        self.assertEqual(
            self.client.get(path, headers=ALICE).json["items"][0]["wording"], "replacement"
        )
        with patch.object(Path, "unlink", side_effect=OSError):
            self.assertEqual(self.client.delete(path, headers=ALICE).status_code, 202)
        self.assertEqual(self.client.get(path, headers=ALICE).status_code, 404)
        self.assertEqual(reconcile(app.config["AI_DATABASE"], self.options), 0)
        for rev in (1, 2):
            self.assertFalse(ingest.original(self.options, head["source_id"], rev).exists())

    def test_denials(self):
        self.upload("a.xlsm", b"x", 415)
        self.upload("a.txt", b"x", 400, approved="false")
        self.upload("../a.txt", b"x", 400)
        self.upload("a.txt", b"a" * (ingest.MAX_BYTES + 1), 413)
        self.upload("a.txt", b"a" * ingest.MAX_BYTES, 422)
        self.upload("a.docx", b"bad", 422)
        result = self.upload("scan.pdf", pdf([None]), 422)
        self.assertEqual(result["gaps"][0]["locator"]["page"], 1)
        self.configure(False)
        self.upload("a.txt", b"x", 403)

    def test_profile(self):
        app.config["AI_AGENT_ADMINS"] = "alice"
        target = ROOT.removesuffix("sources") + "profile"
        saved = self.client.put(
            target,
            headers={**ALICE, "Idempotency-Key": str(uuid4())},
            json={"expected_revision": 0, "policy": policy()},
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        self.addCleanup(self.clear_profile, saved.json["profile_id"])
        self.upload("a.txt", b"policy", 409)
        result = self.upload("a.txt", b"policy", profile_revision="1")
        self.assertEqual(result["profile_revision"], 1)
        original = sources.parse

        def revoke(*args):
            blocks = original(*args)
            self.configure(False)
            return blocks

        with patch.object(sources, "parse", revoke):
            self.upload("a.txt", b"private", 403, 1, profile_revision="1")
        self.configure()

    def test_publication_rollback(self):
        head = self.upload("before.txt", b"valid")
        # Simulate a failure after staging the original, before publishing any blocks.
        with patch.object(sources, "Jsonb", side_effect=OSError):
            self.upload("before.txt", b"unpublished", 503, 1)
        path = ROOT + "/" + head["source_id"]
        self.assertEqual(self.client.get(path, headers=ALICE).json["revision"], 1)
        self.assertFalse(ingest.original(self.options, head["source_id"], 2).exists())
        with connect(app.config["AI_DATABASE"]) as db:
            self.assertIsNone(
                db.execute(
                    "SELECT 1 FROM ai_req_file_cleanup WHERE source_id=%s", (head["source_id"],)
                ).fetchone()
            )

    def clear_profile(self, pid):
        with connect(app.config["AI_DATABASE"]) as db:
            db.execute("DELETE FROM ai_req_profiles WHERE profile_id=%s", (pid,))

    def test_upgrade(self):
        migration = Path("services/ai_agent/storage/migrations/044_requirement_sources.sql")
        with connect(app.config["AI_DATABASE"]) as db, db.transaction(force_rollback=True):
            db.execute("CREATE SCHEMA source_upgrade")
            db.execute("SET LOCAL search_path=source_upgrade,public")
            db.execute("CREATE TABLE ai_documents (revision integer)")
            db.execute("INSERT INTO ai_documents VALUES (7)")
            with db.transaction(force_rollback=True):
                db.execute(migration.read_text())
                self.assertEqual(
                    db.execute("SELECT count(*) AS n FROM ai_req_sources").fetchone()["n"], 0
                )
            self.assertIsNone(
                db.execute("SELECT to_regclass('source_upgrade.ai_req_sources') AS t").fetchone()[
                    "t"
                ]
            )
            self.assertEqual(
                db.execute("SELECT revision FROM ai_documents").fetchone()["revision"], 7
            )
