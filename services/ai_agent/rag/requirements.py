"""Local, extractive retrieval of operator-reviewed requirement references."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from observability import ai

from . import retrieve
from .ingest import digest

SEARCH = "requirement_search"
SUMMARY = "requirement_summary"
SKILLS = {
    SEARCH: "Search assigned, approved requirement references with revision and line citations.",
    SUMMARY: "Summarize matching guidance as cited extracts, grouped by authority.",
}
USES = {
    "baseline": "commitment",
    "decision": "commitment",
    "glossary": "terminology",
    "interface": "interface constraint",
    "standard": "guidance",
    "template": "wording aid",
}


class Reference(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    title: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f]+$")
    owner: str = Field(min_length=1, max_length=120, pattern=r"^[^\x00-\x1f]+$")
    edition: str = Field(pattern=r"^[a-zA-Z0-9._-]{1,64}$")
    kind: Literal["baseline", "decision", "glossary", "interface", "standard", "template"]
    rights: str = Field(min_length=1, max_length=300, pattern=r"^[^\x00-\x1f]+$")
    url: str = Field(max_length=500, pattern=r"^https://[a-zA-Z0-9.-]+/[a-zA-Z0-9./_~#-]+$")
    approved: bool
    # Preserve the exact reviewed bytes, including leading lines, for citation coordinates.
    markdown: str = Field(min_length=1, max_length=50000)
    sha256: str = Field(pattern="^[0-9a-f]{64}$")
    expected_revision: int = Field(ge=0, le=2147483647)

    @model_validator(mode="after")
    def check(self):
        if (
            not all(s.strip() for s in (self.title, self.owner, self.rights))
            or not self.approved
            or digest(self.markdown.encode()) != self.sha256
        ):
            raise ValueError("Approval and matching digest required")
        return self

    def publication(self, project):
        key = digest(f"{project}\n{self.title}".encode())
        return f"official/requirements/{key}.md", {
            "publisher": "requirement",
            "version": self.edition,
            "url": self.url,
            "section": self.title,
            "rights": self.rights,
            "file_sha256": self.sha256,
            "requirement": {
                "project": project,
                "owner": self.owner,
                "kind": self.kind,
                "use": USES[self.kind],
                "review": "approved",
                "model_transfer": False,
            },
        }


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    profile_revision: int | None = Field(default=None, strict=True, ge=1, le=2147483647)
    query: str = Field(min_length=1, max_length=2000, pattern=r"^[^\x00]+$")
    top_k: int = Field(default=5, strict=True, ge=1, le=20)
    document_id: UUID | None = None
    revision: int | None = Field(default=None, strict=True, ge=1, le=2147483647)

    @model_validator(mode="after")
    def pin(self):
        if (self.document_id is None) != (self.revision is None):
            raise ValueError("Supply both document ID and revision")
        return self


def permitted(agent, skill):
    return bool(
        agent
        and agent.id != "general"
        and agent.can("research", "knowledge")
        and agent.can("requirement", skill)
    )


def summary(matches):
    """Preserve verbatim evidence. Never infer a commitment from a template or resolve conflicts."""
    groups = {}
    for hit in matches:
        citation = hit["citation"]
        use = citation["official"]["requirement"]["use"]
        groups.setdefault(use, []).append(
            {"quote": hit["excerpt"], "reference": citation["reference"]}
        )
    return groups


def active(db, options, owner, agent, payload, pins=None):
    ids = agent.documents
    if payload and payload.document_id:
        ids = [payload.document_id] if payload.document_id in ids else []
    revision = payload.revision if payload else None
    rows = db.execute(
        """SELECT document_id,revision,scope,source,s.retrieved_at,s.requirement,
                  s.version,s.url,s.section
           FROM ai_documents d JOIN ai_official_sources s USING(document_id,revision)
           WHERE d.owner_id=%s AND scope='knowledge' AND status='ready'
             AND document_id=ANY(%s::uuid[]) AND (%s::int IS NULL OR revision=%s)
             AND s.publisher='requirement' AND s.retired_at IS NULL
             AND s.requirement->>'project'=%s AND s.requirement->>'review'='approved'
             AND d.content_hash=s.section_sha256 AND d.chunk_count>0
             AND d.chunk_count=(SELECT count(*) FROM ai_chunks c
                 WHERE c.document_id=d.document_id AND c.revision=d.revision AND c.version=%s)""",
        (owner, ids, revision, revision, agent.id, options.version),
    ).fetchall()
    if pins is None:
        return rows
    return [r for r in rows if pins.get(str(r["document_id"])) == r["revision"]]


@ai.retrieval("requirement")
def search(db, options, owner, agent, payload, policy=None):
    pins = None
    if policy:
        pins = {p["document_id"]: p["revision"] for p in policy["guidance"]}
    rows = active(db, options, owner, agent, payload, pins)
    # Apply source authority before the result limit, even for a single requested hit.
    hits = []
    for kind in policy["precedence"] if policy else [None]:
        tier = [r for r in rows if kind is None or r["requirement"]["kind"] == kind]
        hits.extend(
            retrieve.rank(
                db,
                options,
                owner,
                False,
                payload.query,
                payload.top_k - len(hits),
                tier,
                published=True,
            )
        )
        if len(hits) == payload.top_k:
            break
    if not hits:
        return []
    # Recheck after Chroma. Never expose stale candidates, excerpts or counts.
    live = {
        (str(r["document_id"]), r["revision"]): r
        for r in active(db, options, owner, agent, payload, pins)
    }
    for index, hit in enumerate(hits, 1):
        ref = hit["citation"]
        row = live.get((ref["document_id"], ref["revision"]))
        if not row or not (ref.get("page") or (ref.get("line_start") and ref.get("line_end"))):
            return []
        expected = {k: row[k] for k in ("requirement", "version", "url", "section")}
        if ref.get("official") != {"publisher": "requirement", **expected}:
            return []
        ref.update(reference=index, reviewed_at=row["retrieved_at"].isoformat())
    return list(hits)
