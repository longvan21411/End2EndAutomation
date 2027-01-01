"""Owner-scoped Research collections. All mutations compare the displayed revision."""

import re
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..agents import project_policy
from ..rag import ingest, retrieve
from ..rag.project_knowledge import ACTIVE_SOURCE, Category, fuse, normalize
from ..schemas import SearchRequest
from . import chat, documents

FIELDS = "collection_id,name,category,description,revision,archived,updated_at"


class Missing(Exception):
    pass


class Search(SearchRequest):
    revision: int = Field(ge=1, le=2147483647)


class CollectionPin(BaseModel):
    model_config = ConfigDict(extra="forbid")
    collection_id: UUID
    revision: int = Field(strict=True, ge=1, le=2147483647)


class Synthesis(SearchRequest):
    collections: list[CollectionPin] = Field(min_length=2, max_length=5)
    top_k: int = Field(default=8, ge=5, le=20)

    @field_validator("collections")
    @classmethod
    def distinct(cls, value):
        if len({p.collection_id for p in value}) != len(value):
            raise ValueError("Choose distinct collections")
        return value


def snapshot(db, owner, revisions, repo):
    rows = db.execute(
        """SELECT collection_id,revision,name FROM ai_research_collections
        WHERE collection_id=ANY(%s::uuid[]) AND owner_id=%s AND NOT archived
        ORDER BY collection_id""",
        (list(revisions), owner),
    ).fetchall()
    if len(rows) != len(revisions):
        raise Missing
    if any(row["revision"] != revisions[row["collection_id"]] for row in rows):
        raise chat.Conflict
    attach(db, owner, repo, rows, {})
    pins = {m["document_id"]: m["revision"] for row in rows for m in row["members"]}
    return rows, pins, review_expiry(db, pins)


def review_expiry(db, pins):
    if not pins:
        return {}
    # Keep project identities private. Only the latest decision per project counts.
    reviews = db.execute(
        f"""WITH latest AS (
            SELECT DISTINCT ON (document_id,project) *
            FROM ai_project_sources WHERE document_id=ANY(%s::uuid[])
            ORDER BY document_id,project,revision DESC
        )
        SELECT d.document_id, max(b.expires_at) FILTER (WHERE {ACTIVE_SOURCE}) AS expiry
        FROM latest b JOIN ai_documents d USING(document_id)
        GROUP BY d.document_id""",
        (list(pins),),
    )
    return {r["document_id"]: r["expiry"] for r in reviews}


def eligible_pins(pins, expiry):
    return {did: rev for did, rev in pins.items() if did not in expiry or expiry[did]}


def playground_scope(db, owner, repo, subject, agent, pin):
    if not targets(db, {agent.id: (agent, True, 0, "draft")}, subject, repo):
        raise project_policy.Denied
    rows, pins, expiry = snapshot(db, owner, {pin.collection_id: pin.revision}, repo)
    reviewed = eligible_pins(pins, expiry)
    allowed = {
        r["document_id"]: r["revision"]
        for r in db.execute(
            f"""SELECT document_id,revision FROM ai_documents
            WHERE document_id=ANY(%s::uuid[]) AND {documents.ACCESS}
            AND scope=ANY(%s::text[]) AND status='ready' AND source NOT LIKE 'official/%%'""",
            (list(reviewed), owner, repo, list(agent.sources)),
        )
        if reviewed[r["document_id"]] == r["revision"]
    }
    return allowed, {
        "name": rows[0]["name"],
        "revision": pin.revision,
        "collection_id": str(pin.collection_id),
        "eligible": len(allowed),
        "review_excluded": len(pins) - len(reviewed),
        "scope_excluded": len(reviewed) - len(allowed),
    }


def reviewed_search(db, options, owner, revisions, repo, query):
    rows, pins, expiry = snapshot(db, owner, revisions, repo)
    eligible = eligible_pins(pins, expiry)
    hits, warnings = ranked(db, options, owner, query, repo, eligible)
    if len(eligible) != len(pins):
        warnings.append("Excluded sources with expired, withdrawn or outdated reviews.")
    for hit in hits:
        until = expiry.get(UUID(hit["citation"]["document_id"]))
        hit["freshness"] = {
            "status": "reviewed" if until else "unknown",
            "expires_at": until.isoformat() if until else None,
        }
    if snapshot(db, owner, revisions, repo) != (rows, pins, expiry):
        raise chat.Conflict
    return rows, hits, warnings


def search(db, options, owner, cid, payload, repo):
    revisions = {cid: payload.revision}
    _, matches, warnings = reviewed_search(db, options, owner, revisions, repo, payload.query)
    return {"matches": matches[: payload.top_k], "warnings": warnings}


def conflicts(findings, matches):
    """Compare explicit values and polarity only across distinct documents."""
    groups = {}
    for finding in findings:
        text = " ".join(normalize(finding["text"]).rstrip(".!?").split())
        claim = re.fullmatch(r"(.+?)(?:\s+(is|are|ships|requires|equals)\s+|:(?!//)|=)(.+)", text)
        if claim:
            # Preserve the predicate so different facts about one subject stay separate.
            value = claim[3].strip()
            key = (claim[1].strip(), claim[2])
        elif re.search(r"\b(?:must|shall|can|should|will)\b", text):
            key = re.sub(r"\bnot ", "", text)
            value = "negative" if key != text else "positive"
        else:
            continue
        groups.setdefault(key, {}).setdefault(value, []).extend(finding["references"])
    result = []
    for values in groups.values():
        refs = sorted(n for numbers in values.values() for n in numbers)
        if len(values) > 1 and len({matches[n - 1]["citation"]["document_id"] for n in refs}) > 1:
            result.append({"references": refs})
    return result


def synthesize(db, options, owner, payload, repo):
    revisions = {p.collection_id: p.revision for p in payload.collections}
    rows, hits, warnings = reviewed_search(db, options, owner, revisions, repo, payload.query)
    origins = {}
    for row in rows:
        origin = {k: row[k] for k in ("collection_id", "name", "revision")}
        origin["collection_id"] = str(origin["collection_id"])
        for member in row["members"]:
            did = member["document_id"]
            origins.setdefault(str(did), []).append(origin)
    # Reserve the best available passage per collection, then diversify by document.
    covered = set()
    documents_seen = set()
    priority = []
    additional = []
    remaining = []
    for hit in hits:
        did = hit["citation"]["document_id"]
        ids = {c["collection_id"] for c in origins[did]}
        if ids - covered:
            priority.append(hit)
        elif did not in documents_seen:
            additional.append(hit)
        else:
            remaining.append(hit)
        covered.update(ids)
        documents_seen.add(did)
    for row in rows:
        if str(row["collection_id"]) not in covered:
            warnings.append(f"No matching passages in {row['name']}.")
    if len(documents_seen) == 1:
        warnings.append("Only one distinct document matched.")

    terms = set(re.findall(r"[\w-]+", normalize(payload.query)))

    def relevance(sentence):
        return len(terms.intersection(re.findall(r"[\w-]+", normalize(sentence))))

    findings = {}
    matches = []
    for hit in (priority + additional + remaining)[: payload.top_k]:
        sentences = re.split(r"(?<=[.!?])\s+|\n+", hit["excerpt"].strip())
        sentence = max(sentences, key=relevance)
        did = hit["citation"]["document_id"]
        matches.append({**hit, "collections": origins[did]})
        finding = findings.setdefault(sentence, {"text": sentence, "references": []})
        finding["references"].append(len(matches))
    return {
        "findings": list(findings.values()),
        "matches": matches,
        "warnings": warnings,
        "conflicts": conflicts(findings.values(), matches),
    }


def ranked(db, options, owner, query, repo, pins):

    warnings = []
    if not pins:
        return [], warnings
    try:
        hits = retrieve.search(db, options, owner, repo, query, 20, documents=pins)
    except (ingest.Unavailable, TimeoutError):
        hits = []
        warnings.append("Semantic search unavailable. Showing keyword matches only.")
    rows = db.execute(
        f"""SELECT document_id,revision,ordinal,excerpt,locator,source FROM ai_chunks
        JOIN ai_documents USING(document_id,revision)
        WHERE document_id=ANY(%s::uuid[]) AND {documents.ACCESS}
        AND status='ready' AND source NOT LIKE 'official/%%'
        ORDER BY document_id,ordinal LIMIT 5001""",
        (list(pins), owner, repo),
    ).fetchall()
    if len(rows) > 5000:
        warnings.append("Keyword search limited to the first 5,000 chunks.")
    data = {}
    semantic = []
    for hit in hits:
        ref = hit["citation"]
        if pins.get(UUID(ref["document_id"])) == ref["revision"]:
            key = (ref["document_id"], int(ref["chunk_id"]))
            semantic.append(key)
            data[key] = hit

    phrase = normalize(query)
    exact = re.compile(r"(?<![\w-])" + re.escape(phrase) + r"(?![\w-])")
    tokens = set(re.findall(r"[\w-]+", phrase))
    scores = {}
    for row in rows[:5000]:
        if pins.get(row["document_id"]) != row["revision"]:
            continue
        excerpt = normalize(row["excerpt"])
        matched = bool(exact.search(excerpt))
        overlap = len(tokens.intersection(re.findall(r"[\w-]+", excerpt)))
        if not matched and not overlap:
            continue
        key = (str(row["document_id"]), row["ordinal"])
        scores[key] = (matched, overlap)
        if key not in data:
            data[key] = {
                "excerpt": row["excerpt"],
                "distance": None,
                "citation": {
                    "document_id": key[0],
                    "revision": row["revision"],
                    "chunk_id": str(key[1]),
                    "source": row["source"],
                    **row["locator"],
                },
            }
    lexical = sorted(scores, key=scores.get, reverse=True)
    ordered = fuse(lexical, semantic)
    ordered.sort(key=lambda key: key in scores and scores[key][0], reverse=True)
    return [data[key] for key in ordered], warnings


class Metadata(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    category: Category = "overview"
    name: str = Field(min_length=1, max_length=120, pattern=r"^[^\x00-\x1f]+$")
    description: str = Field(default="", max_length=1000, pattern=r"^[^\x00]*$")


class Member(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: UUID
    revision: int = Field(strict=True, ge=1, le=2147483647)


class Change(Metadata):
    members: list[Member] = Field(max_length=200)
    assignments: dict[str, str] = Field(default_factory=dict, max_length=100)

    revision: int = Field(strict=True, ge=1, le=2147483647)
    archived: bool = Field(strict=True)


def monitoring(db, owner, repo):
    collections = db.execute(
        f"""WITH accessible AS (
            SELECT document_id, revision, status FROM ai_documents
            WHERE {documents.ACCESS} AND source NOT LIKE 'official/%%'
        ), counts AS (
            SELECT c.collection_id, c.archived,
                count(d.document_id) AS visible,
                count(*) FILTER (WHERE d.status='ready'
                    AND d.revision=m.document_revision) AS ready
            FROM ai_research_collections c
            LEFT JOIN ai_research_members m USING(collection_id)
            LEFT JOIN accessible d USING(document_id)
            WHERE c.owner_id=%s GROUP BY c.collection_id
        )
        SELECT count(*) FILTER (WHERE NOT archived) AS active,
            count(*) FILTER (WHERE archived) AS archived,
            count(*) FILTER (WHERE NOT archived AND ready=0) AS without_ready,
            coalesce(sum(visible-ready) FILTER (WHERE NOT archived),0)::bigint AS stale_pins
        FROM counts""",
        (owner, repo, owner),
    ).fetchone()
    indexing = db.execute(
        """SELECT count(*) FILTER (WHERE status='ready') AS ready,
            count(*) FILTER (WHERE status='failed') AS failed,
            count(*) FILTER (WHERE status='indexing') AS indexing,
            coalesce(sum(chunk_count) FILTER (WHERE status='ready'),0) AS chunks,
            coalesce(sum(embedding_tokens) FILTER (WHERE status='ready'),0)::bigint AS tokens,
            count(*) FILTER (WHERE status='ready' AND embedding_tokens IS NULL) AS unmetered
        FROM ai_documents WHERE owner_id=%s AND scope='knowledge' AND status!='deleting'
        AND source NOT LIKE 'official/%%'""",
        (owner,),
    ).fetchone()
    sync = db.execute(
        """SELECT count(*) AS imports, count(*) FILTER (WHERE auto_update) AS automatic,
            count(*) FILTER (WHERE next_check<=now()) AS due,
            count(*) FILTER (WHERE outcome='retry') AS retry,
            count(*) FILTER (WHERE outcome='changed') AS changed,
            count(*) FILTER (WHERE outcome='duplicate') AS duplicate,
            max(checked_at) AS last_check, min(next_check) AS next_check
        FROM ai_research_sync JOIN ai_documents USING(document_id)
        WHERE owner_id=%s AND scope='knowledge' AND status!='deleting'""",
        (owner,),
    ).fetchone()
    for key in ("last_check", "next_check"):
        if sync[key]:
            sync[key] = sync[key].isoformat()
    return {"collections": collections, "indexing": indexing, "sync": sync}


def listing(db, owner, cursor, limit, repo, targets):
    rows = db.execute(
        f"""SELECT {FIELDS} FROM ai_research_collections
        WHERE owner_id=%s AND (%s::uuid IS NULL OR collection_id>%s)
        ORDER BY collection_id LIMIT %s""",
        (owner, cursor, cursor, limit),
    ).fetchall()
    attach(db, owner, repo, rows, targets)
    return rows


def attach(db, owner, repo, rows, targets):
    by_id = {r["collection_id"]: r for r in rows}
    for row in rows:
        row["members"] = []
        row["assignments"] = {}
    for link in db.execute(
        """SELECT collection_id,agent_id,configuration
        FROM ai_research_assignments WHERE collection_id=ANY(%s::uuid[])""",
        (list(by_id),),
    ):
        key = link["agent_id"]
        if key in targets and link["configuration"] == targets[key]["version"]:
            by_id[link["collection_id"]]["assignments"][key] = link["configuration"]
    for item in db.execute(
        f"""SELECT m.collection_id,m.document_id,d.revision,m.document_revision FROM
        ai_research_members m JOIN ai_documents d USING(document_id)
        WHERE m.collection_id=ANY(%s::uuid[])
        AND (d.revision=m.document_revision OR d.kb_source_id IS NOT NULL)
        AND status='ready' AND {documents.ACCESS} ORDER BY document_id""",
        (list(by_id), owner, repo),
    ):
        collection = by_id[item.pop("collection_id")]
        pinned = item.pop("document_revision")
        if pinned == item["revision"]:
            collection["members"].append(item)
        else:
            collection.setdefault("stale_urls", []).append(
                {"document_id": item["document_id"], "revision": pinned}
            )


def create(db, owner, data):
    row = db.execute(
        f"""INSERT INTO ai_research_collections(owner_id,name,category,description)
        VALUES (%s,%s,%s,%s) RETURNING {FIELDS}""",
        (owner, data.name, data.category, data.description),
    ).fetchone()

    return {**row, "members": [], "assignments": {}}


def lock(db, owner, cid, revision):
    row = db.execute(
        """SELECT revision,archived FROM ai_research_collections
        WHERE collection_id=%s AND owner_id=%s FOR UPDATE""",
        (cid, owner),
    ).fetchone()
    if not row:
        raise Missing
    if row["revision"] != revision:
        raise chat.Conflict
    return row


def update(db, owner, cid, data, repo, targets):
    with db.transaction():
        lock(db, owner, cid, data.revision)
        pins = {m.document_id: m.revision for m in data.members}
        valid = db.execute(
            f"""SELECT document_id,revision,scope FROM ai_documents
            WHERE document_id=ANY(%s::uuid[]) AND {documents.ACCESS} AND status='ready'
            AND source NOT LIKE 'official/%%' ORDER BY document_id FOR SHARE""",
            (list(pins), owner, repo),
        ).fetchall()
        if len(valid) != len(data.members) or any(
            pins[r["document_id"]] != r["revision"] for r in valid
        ):
            raise documents.MissingDocument
        for key, version in data.assignments.items():
            if key not in targets or targets[key]["version"] != version:
                raise project_policy.Denied
            if any(r["scope"] not in targets[key]["sources"] for r in valid):
                raise project_policy.Denied
        db.execute("DELETE FROM ai_research_assignments WHERE collection_id=%s", (cid,))
        if data.assignments and not data.archived:
            with db.cursor() as cur:
                cur.executemany(
                    """INSERT INTO ai_research_assignments
                    (collection_id,agent_id,configuration) VALUES (%s,%s,%s)""",
                    [(cid, key, v) for key, v in data.assignments.items()],
                )
        db.execute("DELETE FROM ai_research_members WHERE collection_id=%s", (cid,))
        if pins:
            with db.cursor() as cur:
                cur.executemany(
                    """INSERT INTO ai_research_members
                    (collection_id,document_id,document_revision) VALUES (%s,%s,%s)""",
                    [(cid, did, rev) for did, rev in pins.items()],
                )
        row = db.execute(
            f"""UPDATE ai_research_collections SET name=%s,description=%s,
            category=%s,archived=%s,revision=revision+1,updated_at=now()
            WHERE collection_id=%s AND owner_id=%s RETURNING {FIELDS}""",
            (data.name, data.description, data.category, data.archived, cid, owner),
        ).fetchone()
        attach(db, owner, repo, [row], targets)
        return row


def targets(db, entries, subject, repo):
    """A personal assignment cannot amend deployment profiles or reviewed project policy."""
    reviewed = {
        row["project"] for row in db.execute("SELECT DISTINCT project FROM ai_project_policy")
    }
    result = {}
    for key, (agent, enabled, _, origin) in entries.items():
        if key == "general" or origin == "environment" or key in reviewed or not enabled:
            continue
        if agent.subjects is not None and subject not in agent.subjects:
            continue
        scopes = agent.sources & ({"knowledge", "repository"} if repo else {"knowledge"})
        if scopes:
            result[key] = {
                "name": agent.name,
                "version": agent.configuration_version,
                "sources": sorted(scopes),
            }
    return result


def resolve(db, owner, repo, targets):
    """Resolve current pins separately from the persistent profile and its version."""
    result = {}
    if not targets:
        return result
    for row in db.execute(
        f"""SELECT a.agent_id,a.configuration,m.document_id,d.revision,d.scope
        FROM ai_research_assignments a JOIN ai_research_collections c USING(collection_id)
        JOIN ai_research_members m USING(collection_id) JOIN
        (SELECT document_id,scope,revision FROM ai_documents
         WHERE {documents.ACCESS} AND status='ready' AND source NOT LIKE 'official/%%') d
        ON d.document_id=m.document_id AND d.revision=m.document_revision
        WHERE c.owner_id=%s AND NOT c.archived AND a.agent_id=ANY(%s::text[])""",
        (owner, repo, owner, list(targets)),
    ):
        key = row["agent_id"]
        target = targets[key]
        if row["configuration"] == target["version"] and row["scope"] in target["sources"]:
            result.setdefault(key, {})[row["document_id"]] = row["revision"]
    expiry = review_expiry(db, {did for pins in result.values() for did in pins})
    return {key: eligible_pins(pins, expiry) for key, pins in result.items()}


def fingerprint(pins):
    return project_policy.digest(sorted((str(k), v) for k, v in pins.items())) if pins else None
