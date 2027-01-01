"""Reviewed bindings over existing indexed documents. Native ACLs remain authoritative."""

import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..agents import project_policy as policy
from ..agents.registry import Assistant
from ..storage import chat, documents
from . import ingest, retrieve

Category = Literal[
    "overview",
    "glossary",
    "architecture",
    "requirements",
    "api",
    "code",
    "build",
    "test",
    "incident",
    "lesson",
]
ID = r"[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}"


class Pin(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    document_id: str = Field(pattern="^" + ID + "$")
    binding_revision: int = Field(ge=1, le=2147483647)
    ordinal: int = Field(ge=0, le=2147483647)

    def read(self, ctx, category):
        doc = ctx.visible().get(self.document_id)
        if not doc or doc["category"] != category or doc["revision"] != self.binding_revision:
            raise policy.Denied
        chunk = ctx.db.execute(
            """SELECT excerpt,locator FROM ai_chunks
            WHERE document_id=%s AND revision=%s AND ordinal=%s""",
            (self.document_id, doc["document_revision"], self.ordinal),
        ).fetchone()
        if not chunk:
            raise policy.Denied
        return {
            **chunk,
            **self.model_dump(),
            "source": doc["source"],
            "revision": doc["document_revision"],
            "digest": doc["digest"],
        }


class Publish(policy.Change):
    document_id: str = Field(pattern="^" + ID + "$")
    document_revision: int = Field(ge=1)
    authority: str = Field(min_length=1, max_length=100, pattern=r"\S")
    category: Category
    audience: Literal["owner", "repository"]
    expires_at: str = Field(max_length=40)

    @model_validator(mode="after")
    def expiry(self):
        date = datetime.fromisoformat(self.expires_at)
        if not date.tzinfo or date <= datetime.now(UTC):
            raise ValueError
        return self


class Search(policy.Query):
    query: str = Field(min_length=1, max_length=500, pattern=r"\S")
    category: Category | None = None
    namespace: str | None = Field(default=None, pattern=r"^[\w][\w./-]{0,63}$")
    limit: int = Field(default=10, ge=1, le=25)


@dataclass
class Workspace:
    db: object
    agent: Assistant
    owner: UUID
    repo: bool
    options: ingest.Options
    revision: int
    actions: list
    admin: bool
    approver: bool
    reviewers: set
    key: str | None

    def require(self, action):
        if action not in self.actions:
            raise policy.Denied

    def write(self, operation, payload, apply):
        decision = policy.review(
            self.db,
            self.agent,
            self.owner,
            operation,
            payload,
            self.key,
            self.admin,
            self.approver,
            self.reviewers,
            self.revision,
            apply,
        )
        return {"decision_id": decision, "intent": payload.intent}

    def visible(self):
        return visible(self.db, self.agent, self.owner, self.repo)


ACTIVE_SOURCE = """NOT b.withdrawn AND b.document_revision=d.revision AND
        b.digest=d.content_hash AND b.expires_at>clock_timestamp()"""


def inventory(db, agent, owner, repo):
    rows = db.execute(
        f"""SELECT d.document_id,d.source,d.scope,d.revision AS document_revision,
        d.content_hash AS digest,c.version,c.excerpt AS preview,
        coalesce(b.revision,0) AS revision,b.authority,b.category,b.audience,
        b.created_at,b.expires_at,b.withdrawn,
        coalesce({ACTIVE_SOURCE},false) AS active
        FROM ai_documents d
        JOIN LATERAL (SELECT excerpt,version FROM ai_chunks
        WHERE document_id=d.document_id AND revision=d.revision ORDER BY ordinal LIMIT 1)c ON true
        LEFT JOIN LATERAL (SELECT revision,authority,category,audience,created_at,expires_at,
            withdrawn,document_revision,digest FROM ai_project_sources
        WHERE project=%s AND document_id=d.document_id ORDER BY revision DESC LIMIT 1)b ON true
        WHERE {documents.ACCESS} AND d.document_id=ANY(%s::uuid[]) AND d.scope=ANY(%s::text[])
        AND d.source NOT LIKE 'official/%%' ORDER BY d.document_id""",
        (agent.id, owner, repo, agent.documents, list(agent.sources)),
    ).fetchall()
    return {str(r["document_id"]): r for r in rows}


def visible(db, agent, owner, repo):
    return {k: v for k, v in inventory(db, agent, owner, repo).items() if v["active"]}


def fingerprint(rows):
    return policy.digest(sorted((k, r["revision"], r["digest"]) for k, r in rows.items()))


def sources(ctx, path, payload):
    if type(payload) is policy.Query:
        ctx.require("sources.search")
        items = list(
            (
                inventory(ctx.db, ctx.agent, ctx.owner, ctx.repo) if ctx.admin else ctx.visible()
            ).values()
        )
        for item in items:
            if item["withdrawn"] or (item["revision"] and not item["active"]):
                item["preview"] = ""
        return {"items": items[:100], "truncated": len(items) > 100}
    ctx.require("sources.publish")
    withdrawing = path.startswith("sources/")
    did = path.split("/")[1] if withdrawing else payload.document_id

    def save(decision):
        row = inventory(ctx.db, ctx.agent, ctx.owner, ctx.repo).get(did)
        if not row:
            raise policy.Denied
        if row["revision"] != payload.expected_revision:
            raise chat.Conflict
        if withdrawing:
            if not row["revision"] or row["withdrawn"]:
                raise chat.Conflict
            fields = row
        else:
            if row["document_revision"] != payload.document_revision:
                raise chat.Conflict
            if payload.audience != ("owner" if row["scope"] == "knowledge" else "repository"):
                raise policy.Denied
            if any(v["digest"] == row["digest"] and k != did for k, v in ctx.visible().items()):
                raise chat.Conflict
            fields = payload.model_dump()
        ctx.db.execute(
            """INSERT INTO ai_project_sources
            (project,document_id,revision,document_revision,digest,category,audience,
             authority,expires_at,withdrawn,decision_id)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (
                ctx.agent.id,
                did,
                row["revision"] + 1,
                row["document_revision"],
                row["digest"],
                fields["category"],
                fields["audience"],
                fields["authority"],
                fields["expires_at"],
                withdrawing,
                decision,
            ),
        )

    if payload.intent != "approve" and did not in inventory(ctx.db, ctx.agent, ctx.owner, ctx.repo):
        raise policy.Denied
    return ctx.write(path, payload, save)


def normalize(text):
    return unicodedata.normalize("NFKC", text).casefold().strip()


def fuse(*lists):
    scores = {}
    for items in lists:
        for i, key in enumerate(dict.fromkeys(items)):
            scores[key] = scores.get(key, 0) + 1 / (61 + i)
    return sorted(scores, key=lambda k: (-scores[k], k))


def rank(
    db, agent, owner, repo, options, query, limit, category=None, scope="documents", namespace=None
):
    rows = visible(db, agent, owner, repo)
    selected = {
        k: v
        for k, v in rows.items()
        if (not category or v["category"] == category)
        and (scope == "documents" or v["scope"] == scope)
    }
    expansions = []
    original = query
    if "terms.read" in policy.head(db, agent)[1]:
        from ..agents import project_terms

        query, expansions = project_terms.expand(db, agent, rows, original, namespace)
        if query is None:
            return [], ["Choose a domain in Project terms before searching."]
    if not selected:
        return [], ["No current approved evidence"]
    gaps = []
    try:
        hits = retrieve.search(
            db, options, owner, repo, query, limit, scope, documents={UUID(k) for k in selected}
        )
    except (ingest.Unavailable, TimeoutError):
        hits = []
        gaps.append("Semantic index unavailable. Exact matches only.")
    semantic = [(h["citation"]["document_id"], int(h["citation"]["chunk_id"])) for h in hits]
    chunks = db.execute(
        """SELECT document_id,ordinal,excerpt,locator FROM ai_chunks
        JOIN ai_documents USING(document_id,revision)
        WHERE document_id=ANY(%s::uuid[]) ORDER BY document_id,ordinal LIMIT 5001""",
        (list(selected),),
    ).fetchall()
    if len(chunks) > 5000:
        gaps.append("Lexical scan limited to 5000 chunks")
    data = {(str(r["document_id"]), r["ordinal"]): r for r in chunks[:5000]}
    phrase = normalize(query)
    tokens = set(re.findall(r"[\w-]+", phrase))

    def score(key):
        text = normalize(data[key]["excerpt"])
        return (phrase in text, len(tokens.intersection(re.findall(r"[\w-]+", text))))

    lexical = sorted((k for k in data if any(score(k))), key=score, reverse=True)
    # The lexical budget must not discard semantic results beyond that window.
    for key, hit in zip(semantic, hits, strict=True):
        if key not in data and key[0] in selected:
            citation = hit["citation"]
            if citation["revision"] == selected[key[0]]["document_revision"]:
                data[key] = {"excerpt": hit["excerpt"], "locator": citation}
    results = []
    for k in fuse(lexical, semantic):
        if k not in data:
            continue
        did, n = k
        doc = selected[did]
        pin = {
            "document_id": did,
            "revision": doc["document_revision"],
            "chunk_id": str(n),
            "source": doc["source"],
            **data[k]["locator"],
        }
        results.append(
            {
                "excerpt": data[k]["excerpt"],
                "citation": pin,
                "expansions": expansions,
                "binding_revision": doc["revision"],
                "authority": doc["authority"],
                "category": doc["category"],
                "digest": doc["digest"],
            }
        )
        if len(results) == limit:
            break
    if "terms.read" in policy.head(db, agent)[1]:
        from ..agents import project_terms

        if project_terms.expand(db, agent, rows, original, namespace) != (query, expansions):
            raise chat.Conflict
    if fingerprint(rows) != fingerprint(visible(db, agent, owner, repo)):
        raise chat.Conflict
    return results, gaps if results else gaps + ["Insufficient evidence"]


def schema(method, path):
    from ..agents import project_architecture, project_terms

    if path.split("/")[0] == "components":
        return project_architecture.schema(method, path)
    if path.startswith("terms/"):
        return project_terms.schema(method, path)
    if method == "DELETE" and re.fullmatch("sources/" + ID, path):
        return policy.Change
    return {
        ("POST", "sources"): Publish,
        ("GET", "sources"): policy.Query,
        ("POST", "search"): Search,
    }.get((method, path))


def dispatch(ctx, path, payload):
    from ..agents import project_architecture, project_terms

    if path.split("/")[0] == "components":
        return project_architecture.dispatch(ctx, path, payload)
    if path.startswith("terms/"):
        ctx.require("sources.search")
        if isinstance(payload, project_terms.Resolve):
            try:
                return project_terms.resolve(ctx, payload)
            except ValueError:
                raise chat.Conflict from None
        return project_terms.publish(ctx, path, payload)
    if path == "search":
        ctx.require("sources.search")
        items, gaps = rank(
            ctx.db,
            ctx.agent,
            ctx.owner,
            ctx.repo,
            ctx.options,
            payload.query,
            payload.limit,
            payload.category,
            namespace=payload.namespace,
        )
        return {"items": items, "gaps": gaps, "evidence": [r["citation"] for r in items]}
    return sources(ctx, path, payload)
