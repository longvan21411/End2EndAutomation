"""Bounded project search and server-rendered, source-pinned exports."""

import io
import json
import textwrap
from typing import Literal
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from pydantic import Field

from ..storage import requirement_records
from .requirement_conflicts import Request, Selection


class Search(Request):
    kind: Literal[
        "drafts",
        "specifications",
        "baselines",
        "clarifications",
        "stories",
        "cases",
        "changes",
        "conflicts",
        "reviews",
        "answers",
        "change-decisions",
    ]
    query: str = Field(default="", max_length=160, pattern=r"^[^\x00]*$")
    page: int = Field(strict=True, ge=0, le=10000, default=0)


class Export(Selection):
    format: Literal["json", "md", "pdf", "xlsx"]


def search(db, scope, subject, payload):
    if payload.kind == "drafts":
        rows = db.execute(
            """SELECT r.requirement_id::text,r.requirement_key,r.revision,
            r.source_id::text,r.source_revision,v.wording,v.sha256
            FROM ai_req_quality_peers p JOIN ai_req_requirements r
            USING(owner_id,project,requirement_id,revision)
            JOIN ai_req_versions v USING(requirement_id,revision)
            WHERE p.owner_id=%s AND p.project=%s AND p.profile_revision=%s
            AND strpos(lower(r.requirement_key || ' ' || v.wording),lower(%s))>0
            ORDER BY r.requirement_key LIMIT 11 OFFSET %s""",
            (*scope, payload.profile_revision, payload.query, payload.page * 10),
        ).fetchall()
    else:
        rows = db.execute(
            """SELECT r.record_id::text,r.created_at,
            r.owner_id=%s AS owned,r.receipt->>'packet' AS packet,r.receipt->>'digest' AS digest,
            coalesce(r.receipt->>'name',r.receipt->'business'->>'proposed_goal',
            r.receipt->'proposal'->>'feature',r.receipt->>'rationale',r.kind) AS title
            FROM ai_req_records r WHERE (r.owner_id=%s OR
            (r.kind IN ('specifications','reviews') AND r.receipt->>'reviewer'=%s)) AND r.project=%s
            AND r.kind=%s AND (r.receipt->>'profile_revision')::int=%s
            AND strpos(lower(r.record_id::text || ' ' ||
                coalesce(r.receipt->>'name',r.receipt->'business'->>'proposed_goal',
                r.receipt->'proposal'->>'feature',r.receipt->>'rationale',r.kind)),lower(%s))>0
            ORDER BY r.created_at DESC,r.record_id LIMIT 11 OFFSET %s""",
            (
                scope[0],
                scope[0],
                subject,
                scope[1],
                payload.kind,
                payload.profile_revision,
                payload.query,
                payload.page * 10,
            ),
        ).fetchall()
    return {"items": rows[:10], "more": len(rows) > 10, "page": payload.page}


def workbook(rows):
    """Inline string cells only. Untrusted text can never become a formula or a URL."""
    out = io.BytesIO()
    ns = "http://schemas.openxmlformats.org/"
    rel = ns + "officeDocument/2006/relationships"
    sheet = ns + "spreadsheetml/2006/main"
    mime = "application/vnd.openxmlformats-officedocument."

    def relationships(kind, path):
        return (
            f'<Relationships xmlns="{ns}package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{rel}/{kind}" Target="{path}"/></Relationships>'
        )

    with ZipFile(out, "w", ZIP_DEFLATED) as z:
        z.writestr(
            "[Content_Types].xml",
            f'<Types xmlns="{ns}package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
            'relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
            f'<Override PartName="/xl/workbook.xml" ContentType="{mime}spreadsheetml.'
            'sheet.main+xml"/>'
            f'<Override PartName="/xl/worksheets/sheet1.xml" ContentType="{mime}spreadsheetml.'
            'worksheet+xml"/></Types>',
        )
        z.writestr("_rels/.rels", relationships("officeDocument", "xl/workbook.xml"))
        z.writestr(
            "xl/_rels/workbook.xml.rels", relationships("worksheet", "worksheets/sheet1.xml")
        )
        z.writestr(
            "xl/workbook.xml",
            f'<workbook xmlns="{sheet}" xmlns:r="{rel}"><sheets>'
            '<sheet name="Requirements" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        data = []
        for line in rows:
            cells = []
            for cell in line:
                safe = escape("".join(c for c in str(cell) if c.isprintable() or c in "\t\r\n"))
                cells.append(f'<c t="inlineStr"><is><t xml:space="preserve">{safe}</t></is></c>')
            data.append("<row>" + "".join(cells) + "</row>")
        z.writestr(
            "xl/worksheets/sheet1.xml",
            f'<worksheet xmlns="{sheet}"><sheetData>' + "".join(data) + "</sheetData></worksheet>",
        )
    return out.getvalue()


def render(snapshot, fmt):
    if fmt == "json":
        return json.dumps(snapshot, ensure_ascii=False, indent=2).encode(), "application/json"
    members = snapshot["members"]
    meta = [[k, v] for k, v in snapshot.items() if k != "members"]
    if fmt == "xlsx":
        keys = list(members[0])
        rows = [*meta, keys, *[[m[k] for k in keys] for m in members]]
        return workbook(rows), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    lines = ["Requirement snapshot", *(f"{k} = {v}" for k, v in meta)]
    for member in members:
        lines.extend(["", *(f"{k} = {v}" for k, v in member.items())])
    if fmt == "md":
        # Indented code keeps HTML, links and Markdown directives inert.
        return (
            "# Requirement snapshot\n\n"
            + "\n".join("    " + line for line in "\n".join(lines[1:]).splitlines())
        ).encode(), "text/markdown"
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen.canvas import Canvas

    pdfmetrics.registerFont(TTFont("Vera", "Vera.ttf"))
    buf = io.BytesIO()
    pdf = Canvas(buf, pagesize=(612, 792))
    pdf.setTitle("Requirement snapshot")
    y = 0
    for line in "\n".join(lines).splitlines():
        for part in textwrap.wrap(line, 64) or [""]:
            if y < 48:
                if y:
                    pdf.showPage()
                y = 740
                pdf.setFont("Vera", 8)
            pdf.drawString(36, y, part)
            y -= 12
    pdf.save()
    return buf.getvalue(), "application/pdf"


def snapshot(db, scope, payload, profile, request_id):
    rows = requirement_records.selection(db, scope, payload.members, payload.profile_revision)
    return {
        "project": scope[1],
        "profile_revision": payload.profile_revision,
        "profile_digest": profile["digest"] if profile else None,
        "request_id": request_id,
        "members": rows,
    }
