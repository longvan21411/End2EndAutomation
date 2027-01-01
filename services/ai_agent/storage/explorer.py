"""Read-only projections. Discovery never grants access to new tables or fields."""

from typing import Literal
from uuid import UUID

import httpx
from psycopg import sql
from pydantic import BaseModel, ConfigDict, Field

from ..rag.embeddings import Chroma, embed
from ..rag.ingest import Unavailable, digest, original
from .documents import revision_key


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    mode: Literal["catalog", "rows", "flow", "integrity", "similar", "audit"] = "catalog"
    database: Literal["postgres", "chroma"] = "postgres"
    namespace: str = Field(default="public", max_length=128)
    name: str = Field(default="", max_length=512)
    page: int = Field(default=0, ge=0, le=1000000)
    size: Literal[10, 25, 50, 100] = 25
    search: str = Field(default="", max_length=500)
    column: str = Field(default="", max_length=128)
    exact: bool = False
    sort: str = Field(default="", max_length=128)
    desc: bool = False
    id: UUID | None = None
    vector: str = Field(default="", max_length=512)
    prompt: str = Field(default="", max_length=500)


# Only reviewable columns may participate in search, sorting, export or counts.
FIELDS = {
    "ai_agent_token_usage": "usage_id owner_id workflow_id event_id document_id revision "
    "request_id agent_role step model provider input_tokens output_tokens total_tokens "
    "duration_ms attempt status usage_source created_at",
    "ai_principals": "owner_id subject issuer memory_enabled",
    "ai_agent_revisions": "entry_id agent_id revision version enabled "
    "operation changed_at restored_from",
    "ai_user_agents": "agent_id version enabled revision updated_at",
    "ai_agent_versions": "version agent_id created_at",
    "ai_sessions": "session_id owner_id agent_id configuration_version "
    "playground title created_at updated_at",
    "ai_messages": "message_id session_id sequence role content model "
    "usage created_at expires_at owner_id",
    "ai_workflows": "workflow_id session_id sequence status step attempts scheduled_for "
    "created_at updated_at owner_id",
    "ai_actions": "action_id workflow_id operation decision decided_at executed_at owner_id",
    "ai_workflow_events": "event_id workflow_id sequence step role outcome "
    "duration_ms created_at usage agent_io",
    "ai_request_traces": "request_id workflow_id session_id method path "
    "status_code duration_ms created_at owner_id",
    "ai_prompt_logs": "request_id workflow_id level message created_at "
    "status_code duration_ms error_code owner_id",
    "ai_documents": "document_id source scope status revision chunk_count "
    "embedding_tokens updated_at owner_id",
    "ai_official_sources": "document_id revision publisher version url section "
    "retrieved_at retired_at section_sha256 file_sha256",
    "ai_chunks": "vector_id document_id ordinal revision excerpt locator version",
    "ai_memory_entries": "vector_id message_id kind approved_at embedding_version ready owner_id",
    "ai_migrations": "version applied_at",
    "ai_revision_cleanup": "document_id revision",
    "checkpoint_migrations": "v",
    "checkpoints": "thread_id checkpoint_id parent_checkpoint_id checkpoint_ns type",
    "checkpoint_writes": "thread_id checkpoint_id checkpoint_ns task_id idx channel type",
    "checkpoint_blobs": "thread_id checkpoint_ns channel version type",
}
INTERNAL = {
    "ai_agent_revisions",
    "ai_user_agents",
    "ai_migrations",
    "checkpoint_migrations",
    "ai_revision_cleanup",
}
SCOPES = ("knowledge", "repository", "chat_memory", "lessons_learned")
COLLECTIONS = {"bmf_" + scope: scope for scope in SCOPES}


def relation(name, owner, repo, admin):
    if name not in FIELDS or (name in INTERNAL and not admin):
        raise PermissionError
    if admin:
        if name in ("ai_documents", "ai_chunks"):
            return "ai_kb_visible(t.document_id)", ()
        return "TRUE", ()
    if name == "ai_agent_versions":
        return (
            """EXISTS (SELECT FROM ai_sessions s WHERE s.agent_id=t.agent_id
            AND s.configuration_version=t.version AND s.owner_id=%s)""",
            (owner,),
        )
    if name in ("ai_chunks", "ai_official_sources"):
        return (
            """EXISTS (SELECT FROM ai_documents d WHERE d.document_id=t.document_id
            AND ai_kb_visible(t.document_id)
            AND (d.owner_id=%s OR (d.scope='repository' AND %s)))""",
            (owner, repo),
        )
    if name == "ai_documents":
        return "ai_kb_visible(document_id) AND (owner_id=%s OR (scope='repository' AND %s))", (
            owner,
            repo,
        )
    if name == "ai_workflow_events" or name.startswith("checkpoint"):
        key = (
            "w.workflow_id=t.workflow_id"
            if name == "ai_workflow_events"
            else "w.workflow_id::text=t.thread_id"
        )
        return f"EXISTS (SELECT FROM ai_workflows w WHERE {key} AND w.owner_id=%s)", (owner,)
    return "owner_id=%s", (owner,)


def schema(db, ns, name):
    columns = db.execute(
        """SELECT column_name AS name,data_type AS type,is_nullable AS nullable,
        column_default AS default_value FROM information_schema.columns
        WHERE table_schema=%s AND table_name=%s ORDER BY ordinal_position""",
        (ns, name),
    ).fetchall()
    constraints = db.execute(
        """SELECT pg_get_constraintdef(c.oid) AS definition
        FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid
        JOIN pg_namespace n ON n.oid=t.relnamespace WHERE n.nspname=%s AND t.relname=%s
        AND c.contype IN ('p','f','u')""",
        (ns, name),
    ).fetchall()
    indexes = db.execute(
        "SELECT indexdef AS definition FROM pg_indexes WHERE schemaname=%s AND tablename=%s",
        (ns, name),
    ).fetchall()
    return {"structure": columns, "constraints": [r["definition"] for r in constraints + indexes]}


def chroma_get(options, path=""):
    try:
        response = httpx.get(Chroma(options, "knowledge").base + path, timeout=6, trust_env=False)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise Unavailable from exc


def catalog(db, options, owner, repo, admin):
    tables = db.execute(
        """SELECT schemaname AS namespace,tablename AS name FROM pg_tables
        WHERE schemaname !~ '^pg_' AND schemaname!='information_schema'
        AND has_table_privilege(format('%%I.%%I',schemaname,tablename),'SELECT')
        ORDER BY 1,2""",
        (),
    ).fetchall()
    for item in tables:
        name = item["name"]
        item.update(database="postgres", count=None)
        if item["namespace"] != "public" or name not in FIELDS or (name in INTERNAL and not admin):
            continue
        condition, args = relation(name, owner, repo, admin)
        item["count"] = db.execute(
            sql.SQL("SELECT count(*) AS n FROM public.{} t WHERE " + condition).format(
                sql.Identifier(name)
            ),
            args,
        ).fetchone()["n"]
    try:
        collections = chroma_get(options)
    except Unavailable:
        return {"items": tables, "admin": admin, "chroma": False}
    for coll in collections:
        scope = COLLECTIONS.get(coll["name"])
        count = None
        if scope and (scope != "repository" or repo or admin):
            source, args, _ = vector_source(scope, owner, admin)
            count = db.execute("SELECT count(*) AS n FROM (" + source + ") v", args).fetchone()["n"]
        tables.append(
            {
                "database": "chroma",
                "namespace": "default_database",
                "name": coll["name"],
                "count": count,
            }
        )
    return {"items": tables, "admin": admin, "chroma": True}


def page(db, q, source, args, fields, keys):
    if (q.sort and q.sort not in fields) or (q.column and q.column not in fields):
        raise ValueError
    where = sql.SQL("")
    if q.search:
        columns = [q.column] if q.column else fields
        expr = "{}::text = %s" if q.exact else "strpos(lower({}::text),lower(%s))>0"
        where = sql.SQL(" WHERE ") + sql.SQL(" OR ").join(
            sql.SQL(expr).format(sql.Identifier(c)) for c in columns
        )
        args = (*args, *([q.search] * len(columns)))
    base = sql.SQL(" FROM ({}) records").format(source) + where
    total = db.execute(sql.SQL("SELECT count(*) AS n") + base, args).fetchone()["n"]
    order = list(dict.fromkeys(([q.sort] if q.sort else []) + keys))
    sorting = sql.SQL(",").join(
        sql.Identifier(c) + sql.SQL(" DESC" if q.desc else " ASC") for c in order
    )
    rows = db.execute(
        sql.SQL("SELECT *") + base + sql.SQL(" ORDER BY {} LIMIT %s OFFSET %s").format(sorting),
        (*args, q.size, q.page * q.size),
    ).fetchall()
    return {"rows": rows, "total": total, "fields": fields}


def table(db, q, owner, repo, admin):
    name = q.name
    if q.namespace != "public" or name not in FIELDS:
        raise PermissionError
    info = schema(db, q.namespace, name)
    if name in INTERNAL and not admin:
        return dict(**info, restricted=True, rows=[], fields=[], total=0)
    condition, args = relation(name, owner, repo, admin)
    fields = FIELDS[name].split()
    source = sql.SQL("SELECT {} FROM public.{} t WHERE " + condition).format(
        sql.SQL(",").join(map(sql.Identifier, fields)), sql.Identifier(name)
    )
    keys = fields if name.startswith("checkpoint") or name == "ai_revision_cleanup" else fields[:1]
    return {**info, **page(db, q, source, args, fields, keys)}


def vector_source(scope, owner, admin):
    if scope in ("knowledge", "repository"):
        return (
            """SELECT vector_id,document_id,source,ordinal,excerpt,revision,locator
        FROM ai_chunks JOIN ai_documents USING(document_id,revision)
        WHERE scope=%s AND (owner_id=%s OR scope='repository' OR %s) AND status!='deleting'
        AND ai_kb_visible(document_id)""",
            (scope, owner, admin),
            "vector_id document_id source ordinal excerpt revision locator".split(),
        )
    return (
        """SELECT vector_id,message_id,content AS excerpt,approved_at
        FROM ai_memory_entries e JOIN ai_messages USING(owner_id,message_id)
        JOIN ai_principals USING(owner_id) WHERE kind=%s AND ready AND memory_enabled
        AND (owner_id=%s OR %s)""",
        (scope, owner, admin),
        "vector_id message_id excerpt approved_at".split(),
    )


def collection(options, name):
    entry = chroma_get(options, "/" + name)
    return Chroma(options, COLLECTIONS[name]), "/" + str(UUID(entry["id"]))


def vectors(db, q, options, owner, repo, admin):
    scope = COLLECTIONS.get(q.name)
    if not scope or (scope == "repository" and not (repo or admin)):
        raise PermissionError
    source, args, fields = vector_source(scope, owner, admin)
    client, path = collection(options, q.name)
    if q.mode == "audit":
        if not admin:
            raise PermissionError
        batch = client.post(path + "/get", limit=q.size, offset=q.page * q.size, include=[])["ids"]
        linked = {
            r["vector_id"]
            for r in db.execute(
                "SELECT vector_id FROM (" + source + ") v WHERE vector_id=ANY(%s)", (*args, batch)
            )
        }
        return {"checked": len(batch), "unlinked": [i for i in batch if i not in linked]}
    if q.mode == "similar":
        if q.prompt:
            vector = embed([q.prompt])[0]
        else:
            if not db.execute(
                "SELECT 1 FROM (" + source + ") v WHERE vector_id=%s", (*args, q.vector)
            ).fetchone():
                raise PermissionError
            vector = client.post(path + "/get", ids=[q.vector], include=["embeddings"])[
                "embeddings"
            ][0]
        keys = [
            r["key"]
            for r in db.execute(
                "SELECT DISTINCT "
                + (
                    "regexp_replace(vector_id, ':[0-9]+$', '')"
                    if scope in ("knowledge", "repository")
                    else "vector_id"
                )
                + " AS key FROM ("
                + source
                + ") v",
                args,
            )
        ]
        if not keys:
            return {"matches": []}
        hits = client.post(
            path + "/query",
            query_embeddings=[vector],
            n_results=10,
            where={"revision_key": {"$in": keys}},
            include=["distances"],
        )
        scores = dict(zip(hits["ids"][0], hits["distances"][0], strict=True))
        matches = db.execute(
            "SELECT * FROM (" + source + ") v WHERE vector_id=ANY(%s)", (*args, list(scores))
        ).fetchall()
        return {
            "matches": sorted(
                [{**m, "distance": scores[m["vector_id"]]} for m in matches],
                key=lambda m: m["distance"],
            )
        }
    data = page(db, q, sql.SQL(source), args, fields, ["vector_id"])
    rows = data["rows"]
    if rows:
        batch = client.post(
            path + "/get", ids=[r["vector_id"] for r in rows], include=["embeddings", "metadatas"]
        )
        lookup = {
            vid: (vec, meta)
            for vid, vec, meta in zip(
                batch["ids"], batch["embeddings"], batch["metadatas"], strict=True
            )
        }
        for row in rows:
            vec, meta = lookup.get(row["vector_id"], (None, None))
            row.update(
                embedding=vec,
                dimensions=len(vec) if vec else None,
                metadata={"revision_key": (meta or {}).get("revision_key")} if vec else None,
                stored=vec is not None,
            )
    return data


def integrity(db, q, options, owner, repo, admin):
    doc = db.execute(
        """SELECT document_id,scope,revision,chunk_count,status,content_hash FROM ai_documents
        WHERE document_id=%s AND ai_kb_visible(document_id)
        AND (owner_id=%s OR (scope='repository' AND %s) OR %s)""",
        (q.id, owner, repo, admin),
    ).fetchone()
    if not doc:
        raise PermissionError
    rev = doc["revision"]
    if not rev:
        return {"status": doc["status"], "revision": 0, "verified": False}
    key = revision_key(doc, rev)
    expected = {
        r["vector_id"]
        for r in db.execute(
            "SELECT vector_id FROM ai_chunks WHERE document_id=%s AND revision=%s", (q.id, rev)
        )
    }
    client, path = collection(options, "bmf_" + doc["scope"])
    actual = set(client.post(path + "/get", where={"revision_key": key}, include=[])["ids"])
    file = original(options, q.id, rev)
    present = file.is_file()
    try:
        intact = present and digest(file.read_bytes()) == doc["content_hash"]
    except OSError:
        intact = False
    dimensions = set()
    ids = sorted(expected & actual)
    for offset in range(0, len(ids), 100):
        batch = client.post(path + "/get", ids=ids[offset : offset + 100], include=["embeddings"])
        dimensions.update(len(v) for v in batch["embeddings"])

    return {
        "revision": rev,
        "status": doc["status"],
        "original_present": present,
        "checksum_matches": intact,
        "dimensions": sorted(dimensions),
        "declared": doc["chunk_count"],
        "chunks": len(expected),
        "vectors": len(actual),
        "matched": len(expected & actual),
        "missing": sorted(expected - actual),
        "unexpected": sorted(actual - expected),
        "verified": intact
        and dimensions == {384}
        and expected == actual
        and len(expected) == doc["chunk_count"]
        and doc["status"] == "ready",
    }


def flow(db, q, owner, admin, filter_references):
    row = db.execute(
        """SELECT w.workflow_id,w.status,w.session_id,w.created_at,
        s.agent_id,s.configuration_version,s.created_at AS session_created,
        u.created_at AS prompt_saved,u.content AS prompt,
        u.message_id,a.message_id AS reply_id,a.created_at AS reply_saved,
        a.retrieval,a.citations FROM ai_workflows w JOIN ai_sessions s USING(session_id)
        JOIN ai_messages u ON u.session_id=w.session_id AND u.sequence=w.sequence
        LEFT JOIN ai_messages a ON a.session_id=w.session_id
        AND a.sequence=w.sequence+1 AND a.role='assistant'
        WHERE (w.owner_id=%s OR %s) AND (w.workflow_id=%s OR u.message_id=%s OR a.message_id=%s)""",
        (owner, admin, q.id, q.id, q.id),
    ).fetchone()
    if not row:
        raise PermissionError
    if row["retrieval"] is not None and not admin:
        filter_references(db, owner, row)
    wid = (row["workflow_id"],)
    row["requests"] = db.execute(
        "SELECT request_id,created_at,status_code,duration_ms "
        "FROM ai_prompt_logs WHERE workflow_id=%s ORDER BY created_at",
        wid,
    ).fetchall()
    row["events"] = db.execute(
        "SELECT event_id,created_at,role,step,outcome,duration_ms "
        "FROM ai_workflow_events WHERE workflow_id=%s ORDER BY sequence",
        wid,
    ).fetchall()
    row["checkpoints"] = db.execute(
        "SELECT count(*) AS n FROM checkpoints WHERE thread_id=%s::text", wid
    ).fetchone()["n"]
    return row
