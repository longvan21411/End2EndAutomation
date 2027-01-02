"""Owner-scoped source settings. This store never reads publishers."""

from dataclasses import dataclass
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from ..rag import ingest
from ..rag.requirement_parser import HTML_VERSION
from . import chat, confluence, documents, kb_connectors, kb_policy, research_urls, sharepoint

Name = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[^\x00-\x1f\x7f]+$"
    ),
]
Url = Annotated[str, StringConstraints(min_length=1, max_length=1024)]


class Create(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name
    url: Url
    provider: Literal["url", "confluence", "sharepoint"] = "url"
    mode: Literal["single"] = "single"


class Update(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(strict=True, ge=1, le=2147483647)
    name: Name | None = None
    url: Url | None = None

    @model_validator(mode="after")
    def changed(self):
        fields = self.model_fields_set - {"expected_revision"}
        if not fields or any(getattr(self, key) is None for key in fields):
            raise ValueError
        return self


@dataclass(frozen=True)
class SourceScope:
    owner: UUID
    source: UUID | None
    revision: int
    url: str
    provider: str = "url"
    mode: str = "single"

    def require(self, owner, roots, operation, grants=None):
        # Validate settings only. Acquisition also requires a current source and policy.
        if not owner or owner != self.owner or self.mode != "single":
            raise research_urls.Denied
        if operation != "configure":
            raise research_urls.Denied
        if self.provider == "url":
            research_urls.approved_root(self.url, roots)
            research_urls.file_kind(self.url)
        return kb_connectors.resource(self.provider, self.url, grants)

    def matches_preview(self, purpose, bound_scope):
        # Binding alone never authorizes an operation.
        return (
            purpose == "kb_url"
            and self.source is not None
            and self.revision > 0
            and self == bound_scope
        )


def scope(owner, row):
    return SourceScope(owner, row["id"], row["revision"], row["url"], row["provider"], row["mode"])


def settings(owner, row, roots, grants=None):
    if not row.get("active_job"):
        row.pop("active_job", None)
    try:
        scope(owner, row).require(owner, roots, "configure", grants)
    except research_urls.Denied:
        return {**row, "allowed": False}
    if not row.get("document"):
        row.pop("document", None)
    return {**row, "allowed": True}


FIELDS = "id,name,url,provider,mode,revision,created_at,updated_at"


READ_FIELDS = (
    FIELDS
    + """, (SELECT json_build_object(
    'status',CASE WHEN ai_kb_visible(d.document_id) THEN 'ready' ELSE 'unavailable' END,
    'revision',d.revision,'chunk_count',d.chunk_count)
    FROM ai_documents d WHERE d.kb_source_id=ai_kb_url_sources.id
    AND d.source=ai_kb_url_sources.url) AS document,
    (SELECT job_id FROM ai_kb_url_jobs j WHERE j.source_id=ai_kb_url_sources.id
      AND j.state IN ('queued','running')) AS active_job"""
)


class PreviewExpired(chat.Conflict):
    pass


class Missing(Exception):
    pass


class Duplicate(chat.Conflict):
    pass


def create(db, owner, name, url, *, roots, provider="url", grants=None):
    resource = SourceScope(owner, None, 0, url, provider).require(owner, roots, "configure", grants)
    return db.execute(
        f"""INSERT INTO ai_kb_url_sources(owner_id,name,url,provider,resource_id)
            VALUES (%s,%s,%s,%s,%s) RETURNING {FIELDS}""",
        (owner, name, url, provider, resource),
    ).fetchone()


def listing(db, owner, cursor, limit):
    return db.execute(
        f"""SELECT {READ_FIELDS} FROM ai_kb_url_sources
            WHERE owner_id=%s AND archived_at IS NULL AND (%s::uuid IS NULL OR id>%s)
            ORDER BY id LIMIT %s""",
        (owner, cursor, cursor, limit + 1),
    ).fetchall()


def knowledge_points(chunks):
    """Extract bounded, distinct headings and lines from saved text only."""
    headings, lines = [], []
    for chunk in chunks:
        headings.extend(chunk["headings"] or [])
        lines.extend(chunk["excerpt"].splitlines())
    points = []
    seen = set()
    for candidate in headings + lines:
        text = " ".join(candidate.split()).strip("\u200b")
        text = text.removeprefix("- ").removeprefix("• ")
        if text.startswith("#") and " " in text and not text.split(" ", 1)[0].strip("#"):
            text = text.split(" ", 1)[1]
        if not text or text.casefold() in {"skip to main content", "skip to content"}:
            continue
        if len(text) > 200:
            text = text[:199].rsplit(" ", 1)[0] + "…"
        if text.casefold() not in seen:
            points.append(text)
            seen.add(text.casefold())
        if len(points) == 5:
            break
    return points


def knowledge(db, owner, sid, cursor, limit):
    """Show the newest accessible revisions, including children of a website crawl."""
    rows = db.execute(
        """WITH saved AS (
            SELECT p.page_id,p.url,d.document_id,d.revision,d.chunk_count,d.updated_at
            FROM ai_kb_url_pages p JOIN ai_documents d ON d.document_id=p.document_id
              AND d.owner_id=p.owner_id AND d.kb_source_id=p.source_id
              AND d.revision=p.document_revision
            WHERE p.owner_id=%s AND p.source_id=%s AND d.status='ready'
              AND ai_kb_visible(d.document_id)
              AND (%s::uuid IS NULL OR (d.updated_at,p.page_id) < (
                  SELECT prev.updated_at,prior.page_id FROM ai_kb_url_pages prior
                  JOIN ai_documents prev ON prev.document_id=prior.document_id
                  WHERE prior.owner_id=%s AND prior.source_id=%s AND prior.page_id=%s))
            ORDER BY d.updated_at DESC,p.page_id DESC LIMIT %s
        )
        SELECT page_id,url,revision,chunk_count,updated_at,
          ARRAY(SELECT jsonb_build_object('excerpt', c.excerpt, 'headings', c.locator->'headings')
                FROM ai_chunks c WHERE c.document_id=saved.document_id
                AND c.revision=saved.revision ORDER BY c.ordinal LIMIT 12) AS chunks
        FROM saved ORDER BY updated_at DESC,page_id DESC""",
        (owner, sid, cursor, owner, sid, cursor, limit + 1),
    ).fetchall()
    for row in rows:
        row["points"] = knowledge_points(row.pop("chunks"))
    return rows


def get(db, owner, sid, *, lock=False):
    row = db.execute(
        f"""SELECT {READ_FIELDS} FROM ai_kb_url_sources
            WHERE owner_id=%s AND id=%s AND archived_at IS NULL"""
        + (" FOR UPDATE" if lock else ""),
        (owner, sid),
    ).fetchone()
    if not row:
        raise Missing
    return row


def change(db, owner, sid, revision, *, roots="", name=None, url=None, archive=False, grants=None):
    with db.transaction():
        row = get(db, owner, sid, lock=True)
        if row["revision"] != revision:
            raise chat.Conflict
        resource = None
        if not archive:
            resource = scope(owner, {**row, "url": row["url"] if url is None else url}).require(
                owner, roots, "configure", grants
            )
        if (
            url is not None
            and url != row["url"]
            and db.execute("SELECT 1 FROM ai_kb_url_pages WHERE source_id=%s", (sid,)).fetchone()
        ):
            raise chat.Conflict
        db.execute(
            "DELETE FROM ai_research_url_previews WHERE owner_id=%s AND source_id=%s", (owner, sid)
        )
        db.execute(
            """UPDATE ai_kb_url_jobs SET state='cancelled',stage='cancelled',
                     lease=NULL,lease_until=NULL,updated_at=now()
                     WHERE source_id=%s AND state IN ('queued','running')""",
            (sid,),
        )
        if archive:
            if name is not None or url is not None:
                raise chat.Conflict
            db.execute("DELETE FROM ai_research_sync WHERE managed_source=%s", (sid,))
            db.execute(
                "UPDATE ai_kb_url_pages SET access_state='withdrawn' WHERE source_id=%s", (sid,)
            )
        return db.execute(
            f"""UPDATE ai_kb_url_sources SET name=coalesce(%s,name),url=coalesce(%s,url),
                resource_id=coalesce(%s,resource_id),revision=revision+1,updated_at=now(),
                archived_at=CASE WHEN %s THEN now() END
                WHERE owner_id=%s AND id=%s RETURNING {FIELDS}""",
            (name, url, resource, archive, owner, sid),
        ).fetchone()


class Crawl(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    mode: Literal["crawl"]
    max_depth: int = Field(ge=0, le=2)
    max_pages: int = Field(ge=1, le=10)


class Preview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    crawl: Crawl | None = None
    expected_revision: int = Field(strict=True, ge=1, le=2147483647)


class Confirm(Preview):
    preview_id: UUID


@dataclass
class Acquisition:
    scope: SourceScope
    config: dict
    token: UUID | None = None
    crawl: dict | None = None
    grant_id: str | None = None

    def authorize_source(self, db):
        s = self.scope
        if s.provider == "url":
            kb_policy.current(db, self.config)
            s.require(s.owner, self.roots, "configure")
            return None
        if self.crawl:
            raise research_urls.Denied
        row = db.execute(
            """SELECT subject FROM ai_principals WHERE owner_id=%s
            AND issuer='configured-token'""",
            (s.owner,),
        ).fetchone()
        if not row:
            raise research_urls.Denied
        adapter = kb_connectors.resolve(self.config, row["subject"], s.provider)
        s.require(s.owner, self.roots, "configure", {s.provider: adapter})
        if self.grant_id and self.grant_id != adapter.grant_id:
            raise research_urls.Denied
        self.grant_id = adapter.grant_id
        return adapter

    def download(self, db):
        adapter = self.authorize_source(db)
        if not adapter:
            return research_urls.download(self.scope.url, self.roots)
        try:
            return adapter.read(self.scope.url)
        except (
            confluence.Denied,
            sharepoint.Denied,
            confluence.Unavailable,
            sharepoint.Unavailable,
        ) as exc:
            denied = isinstance(exc, (confluence.Denied, sharepoint.Denied))
            db.execute(
                """UPDATE ai_kb_url_pages SET checked_at=NULL,
                access_state=CASE WHEN %s THEN 'withdrawn' ELSE 'pending' END
                WHERE source_id=%s AND owner_id=%s""",
                (denied, self.scope.source, self.scope.owner),
            )
            if denied:
                raise research_urls.Denied from None
            raise research_urls.FetchError from None

    @property
    def roots(self):
        return self.config.get("AI_RESEARCH_URL_ROOTS", "")

    def check_content(self, db, url, data, did, match):
        if not match or match["source"] == url:
            return self.check(db, did, match)
        s = self.scope
        # Commit only the candidate's metadata. Never link the matching document.
        with db.transaction():
            self.check(db, did, lock=True)
            if self.token:
                self.pending(db)
            page = db.execute(
                """INSERT INTO ai_kb_url_pages(owner_id,source_id,url,citation_url)
                   VALUES (%s,%s,%s,%s) ON CONFLICT(source_id,url) DO UPDATE
                   SET citation_url=excluded.citation_url RETURNING page_id""",
                (s.owner, s.source, url, url),
            ).fetchone()
            db.execute(
                """INSERT INTO ai_kb_revisions(page_id,digest,outcome)
                   VALUES (%s,%s,'duplicate')""",
                (page["page_id"], ingest.digest(data)),
            )
        raise Duplicate

    def check(self, db, did, match=None, *, lock=False):
        s = self.scope
        current = scope(s.owner, get(db, s.owner, s.source, lock=lock))
        if current != s:
            raise chat.Conflict
        self.authorize_source(db)
        if (
            did
            and not db.execute(
                """SELECT 1 FROM ai_documents WHERE document_id=%s AND kb_source_id=%s
               AND NOT EXISTS (SELECT FROM ai_research_sync WHERE document_id=%s
                   AND managed_source IS DISTINCT FROM %s)""",
                (did, s.source, did, s.source),
            ).fetchone()
        ):
            raise chat.Conflict
        if match and match["document_id"] != did:
            raise chat.Conflict

    def pending(self, db):
        s = self.scope
        row = db.execute(
            """SELECT *,expires_at<=clock_timestamp() AS expired
               FROM ai_research_url_previews WHERE owner_id=%s AND preview_id=%s""",
            (s.owner, self.token),
        ).fetchone()
        if not row or not s.matches_preview(
            row["purpose"],
            SourceScope(
                s.owner, row["source_id"], row["source_revision"], row["source"], s.provider
            ),
        ):
            raise chat.Conflict
        self.authorize_source(db)
        if row["crawl"] != self.crawl or row["grant_id"] != self.grant_id:
            raise chat.Conflict
        if row["expired"]:
            raise PreviewExpired
        return row

    def publish(self, db, doc):
        s = self.scope
        self.check(db, doc["document_id"], lock=True)
        self.pending(db)
        if not db.execute(
            """DELETE FROM ai_research_url_previews WHERE owner_id=%s AND preview_id=%s
               AND purpose='kb_url' AND expires_at>clock_timestamp()""",
            (s.owner, self.token),
        ).rowcount:
            raise chat.Conflict
        self.bind(db, doc, s.url)

    def bind(self, db, doc, url, directory=None):
        s = self.scope
        db.execute(
            """INSERT INTO ai_kb_url_pages
               (owner_id,source_id,url,citation_url,document_id,document_revision,access_state,
                checked_at,crawl_directory,grant_id)
               VALUES (%s,%s,%s,%s,%s,%s,'ready',now(),%s,%s)
               ON CONFLICT(source_id,url) DO UPDATE SET document_id=excluded.document_id,
               document_revision=excluded.document_revision,access_state='ready',checked_at=now(),
               crawl_directory=excluded.crawl_directory,grant_id=excluded.grant_id""",
            (
                s.owner,
                s.source,
                url,
                url,
                doc["document_id"],
                doc["revision"],
                directory,
                self.grant_id,
            ),
        )

    def needs_reindex(self, db, options, match):
        if not match:
            return False
        doc = documents.owned_document(db, self.scope.owner, match["document_id"])
        if doc["status"] != "ready" or not documents.intact(db, options, doc):
            db.execute(
                "UPDATE ai_documents SET status='failed' WHERE document_id=%s",
                (doc["document_id"],),
            )
            return True
        if (
            self.scope.provider != "confluence"
            and research_urls.file_kind(self.scope.url) != "html"
        ):
            return False
        return not db.execute(
            """SELECT 1 FROM ai_chunks WHERE document_id=%s AND revision=%s
               AND ordinal=0 AND locator->>'parser'=%s""",
            (match["document_id"], match["revision"], HTML_VERSION),
        ).fetchone()

    def preview(self, db, options):
        s = self.scope
        self.check(db, None)
        if self.crawl and research_urls.file_kind(s.url) != "html":
            raise research_urls.Denied
        data = self.download(db)
        result = research_urls.stage(
            db, options, s.owner, s.url, data, self.namespace(), managed=self
        )
        if self.crawl:
            result["crawl"] = self.crawl
        if self.needs_reindex(db, options, result["duplicate"]):
            result["action"] = "reindex"
        return result

    def namespace(self):
        return f"kb_url:{HTML_VERSION}:{self.grant_id or ''}".encode()

    def progress(self, db, stage):
        # Only the leased worker may execute confirmation.
        raise research_urls.Denied

    def confirm(self, db, options):
        s = self.scope
        row = self.pending(db)
        self.check(db, row["document_id"])
        self.progress(db, "fetching")
        # Recording progress can wait on a concurrent job update.
        self.pending(db)
        data = self.download(db)
        chat.lock(db, f"documents:{s.owner}")
        self.pending(db)
        did, rev = research_urls.current(db, s.owner, s.url)
        match, checksum = research_urls.import_plan(db, s.owner, s.url, data, self.namespace())
        self.check_content(db, s.url, data, did, match)
        # A retry may encounter its own unpublished staging row after a crash.
        initial_retry = rev == 0 and row["document_id"] is None and row["revision"] == 0
        if checksum != row["checksum"] or (
            not initial_retry and (did, rev) != (row["document_id"], row["revision"])
        ):
            raise chat.Conflict
        self.progress(db, "indexing")
        return documents.index(
            db,
            options,
            s.owner,
            s.url,
            data,
            expected_revision=rev,
            managed=self,
            force=self.needs_reindex(db, options, match),
        )


def acquisition(db, owner, sid, payload, config):
    current = scope(owner, get(db, owner, sid))
    if current.revision != payload.expected_revision:
        raise chat.Conflict
    return Acquisition(
        current,
        config,
        getattr(payload, "preview_id", None),
        payload.crawl.model_dump() if payload.crawl else None,
    )
