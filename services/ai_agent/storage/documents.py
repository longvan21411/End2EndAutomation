import psycopg
from psycopg.types.json import Jsonb

from ..rag import design
from ..rag.embeddings import Chroma
from ..rag.ingest import InvalidDocument, ModelUnavailable, Unavailable, digest, original, split
from .chat import Conflict, lock
from .meter import indexing

FIELDS = "document_id,source,scope,revision,status,error,chunk_count,embedding_tokens,updated_at"
ACCESS = (
    "(owner_id=%s OR (scope='repository' AND %s)) AND status!='deleting' "
    "AND ai_kb_visible(document_id)"
)


class MissingDocument(Exception):
    pass


def revision_key(row, revision):
    return f"{row['scope']}:{row['document_id']}:{revision}"


def verify_files(options, row, rev, checksum, ids):
    """Verify the exact persisted original and vector set before publishing."""
    try:
        if digest(original(options, row["document_id"], rev).read_bytes()) != checksum:
            return False
    except FileNotFoundError:
        return False
    client = Chroma(options, row["scope"])
    found = client.post(
        client.collection() + "/get", where={"revision_key": revision_key(row, rev)}, include=[]
    )["ids"]
    return set(found) == set(ids) and len(found) == len(ids)


def intact(db, options, row):
    rev = row["revision"]
    key = revision_key(row, rev)
    stored = db.execute(
        """SELECT vector_id,ordinal,locator FROM ai_chunks
                         WHERE document_id=%s AND revision=%s ORDER BY ordinal""",
        (row["document_id"], rev),
    ).fetchall()
    if (
        not stored
        or len(stored) != row["chunk_count"]
        or any(
            chunk["vector_id"] != f"{key}:{i}" or chunk["ordinal"] != i or not chunk["locator"]
            for i, chunk in enumerate(stored)
        )
    ):
        return False
    return verify_files(options, row, rev, row["content_hash"], [r["vector_id"] for r in stored])


def listing(db, owner, repo, cursor, limit):
    return db.execute(
        f"""SELECT {FIELDS} FROM ai_documents WHERE {ACCESS}
        AND (%s::uuid IS NULL OR (updated_at,document_id)<(
        SELECT updated_at,document_id FROM ai_documents WHERE {ACCESS} AND document_id=%s))
        ORDER BY updated_at DESC,document_id DESC LIMIT %s""",
        (owner, repo, cursor, owner, repo, cursor, limit),
    ).fetchall()


def detail(db, owner, repo, did):
    row = db.execute(
        f"SELECT {FIELDS} FROM ai_documents WHERE {ACCESS} AND document_id=%s", (owner, repo, did)
    ).fetchone()
    if not row:
        raise MissingDocument
    return row


def with_preview(db, row):
    """Include only saved excerpts from the authorized document's active revision."""
    preview = db.execute(
        """SELECT ordinal, excerpt, locator FROM ai_chunks
           WHERE document_id=%s AND revision=%s ORDER BY ordinal LIMIT 3""",
        (row["document_id"], row["revision"]),
    ).fetchall()
    if row["source"].startswith("official/"):
        row["official"] = provenance(db, row["document_id"], row["revision"] or None)
    return {**row, "preview": preview}


def provenance(db, did, revision):
    return db.execute(
        """SELECT publisher,version,url,section,rights,file_sha256,section_sha256,
                  revision,retrieved_at,retired_at,design,requirement FROM ai_official_sources
           WHERE document_id=%s AND (%s::int IS NULL OR revision=%s)
           ORDER BY revision DESC LIMIT 1""",
        (did, revision, revision),
    ).fetchone()


def retire(db, owner, did, revision):
    lock(db, f"documents:{owner}")
    row = owned_document(db, owner, did)
    if row["revision"] != revision:
        raise Conflict
    if not db.execute(
        """UPDATE ai_official_sources SET retired_at=coalesce(retired_at,now())
           WHERE document_id=%s AND revision=%s""",
        (did, revision),
    ).rowcount:
        raise MissingDocument


def owned_document(db, owner, did):
    row = db.execute(
        """SELECT * FROM ai_documents WHERE document_id=%s
                   AND owner_id IS NOT DISTINCT FROM %s""",
        (did, owner),
    ).fetchone()
    if not row:
        raise MissingDocument
    return row


def queue(db, did, revision):
    db.execute(
        "INSERT INTO ai_revision_cleanup VALUES (%s,%s) ON CONFLICT DO NOTHING", (did, revision)
    )


def cleanup(db, options, row):
    did = row["document_id"]
    jobs = db.execute(
        "SELECT revision FROM ai_revision_cleanup WHERE document_id=%s", (did,)
    ).fetchall()
    for job in jobs:
        revision = job["revision"]
        try:
            Chroma(options, row["scope"]).remove(revision_key(row, revision))
            original(options, did, revision).unlink(missing_ok=True)
        except (Unavailable, OSError):
            return False
        db.execute(
            "DELETE FROM ai_revision_cleanup WHERE document_id=%s AND revision=%s", (did, revision)
        )
    if row["status"] == "deleting":
        db.execute("DELETE FROM ai_documents WHERE document_id=%s", (did,))
    return True


def remove(db, options, owner, did):
    lock(db, f"documents:{owner}")
    row = owned_document(db, owner, did)
    with db.transaction():
        if row["revision"]:
            queue(db, did, row["revision"])
        db.execute("UPDATE ai_documents SET status='deleting' WHERE document_id=%s", (did,))
    row["status"] = "deleting"
    return cleanup(db, options, row)


def index(
    db,
    options,
    owner,
    source,
    data,
    *,
    force=False,
    publication=None,
    expected_revision=None,
    provider=None,
    managed=None,
):
    # Serialize writes in this owner's namespace, including duplicate checks.
    lock(db, f"documents:{owner}")
    scope = "repository" if owner is None else "knowledge"
    if source.lower().endswith(".pdf") != data.startswith(b"%PDF-"):
        raise InvalidDocument
    if source.startswith("official/") != bool(publication):
        raise InvalidDocument
    checksum = digest(data)
    row = db.execute(
        """SELECT * FROM ai_documents WHERE owner_id IS NOT DISTINCT FROM %s
                    AND source=%s""",
        (owner, source),
    ).fetchone()
    source_id = managed.scope.source if managed else None
    if row and row["kb_source_id"] != source_id:
        raise Conflict
    if row and row["status"] == "deleting":
        if not cleanup(db, options, row):
            raise Unavailable
        row = None
    if not force:
        duplicate = db.execute(
            f"""SELECT {FIELDS},kb_source_id FROM ai_documents
            WHERE owner_id IS NOT DISTINCT FROM %s AND content_hash=%s
            AND (owner_id IS NOT NULL OR source=%s) AND revision>0 AND status!='deleting'""",
            (owner, checksum, source),
        ).fetchone()
        if duplicate:
            if duplicate.pop("kb_source_id") != source_id:
                raise Conflict
            if publication:
                previous = provenance(db, duplicate["document_id"], duplicate["revision"])
                if not previous or previous["retired_at"] or duplicate["source"] != source:
                    raise Conflict
                changed = any(previous[k] != v for k, v in publication.items())
                if changed and publication.get("requirement"):
                    duplicate = None
                elif changed and not publication.get("design"):
                    raise Conflict
                # A new operator approval can renew expired or revised policy.
                if publication.get("design") and (changed or not design.fresh(previous)):
                    duplicate = None
            if duplicate:
                if managed:
                    with db.transaction():
                        managed.publish(db, duplicate)
                return {**duplicate, "duplicate": True}, 200
    if expected_revision is not None and expected_revision != (row["revision"] if row else 0):
        raise Conflict
    chunks = split(source, data, options)
    if managed:
        chunks = [(text, {**locator, "managed_url": True}) for text, locator in chunks]
    with db.transaction():
        if row is None:
            row = db.execute(
                """INSERT INTO ai_documents(owner_id,scope,source,content_hash,status,kb_source_id)
                VALUES (%s,%s,%s,%s,'indexing',%s) RETURNING *""",
                (owner, scope, source, checksum, source_id),
            ).fetchone()
        did = row["document_id"]
        rev = row["last_revision"] + 1
        db.execute(
            """UPDATE ai_documents SET last_revision=%s,
                    content_hash=CASE WHEN revision=0 THEN %s ELSE content_hash END,
                    status=CASE WHEN kb_source_id IS NOT NULL AND revision>0 AND status='ready'
                        THEN status ELSE 'indexing' END,
                    updated_at=now(),error=NULL WHERE document_id=%s""",
            (rev, checksum, did),
        )
        if publication:
            db.execute(
                """INSERT INTO ai_official_sources
                (document_id,revision,publisher,version,url,section,rights,file_sha256,
                section_sha256,approved_by,retrieved_at,design,requirement)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,coalesce(%s,now()),%s,%s)""",
                (
                    did,
                    rev,
                    publication["publisher"],
                    publication["version"],
                    publication["url"],
                    publication["section"],
                    publication["rights"],
                    publication["file_sha256"],
                    checksum,
                    owner,
                    publication.get("retrieved_at"),
                    Jsonb(publication["design"]) if publication.get("design") else None,
                    Jsonb(publication["requirement"]) if publication.get("requirement") else None,
                ),
            )
            citation = {k: publication[k] for k in ("publisher", "version", "url", "section")}
            if publication.get("design"):
                citation["design"] = publication["design"]
            if publication.get("requirement"):
                citation["requirement"] = publication["requirement"]
            chunks = [(text, {**locator, "official": citation}) for text, locator in chunks]
        queue(db, did, rev)
    key = revision_key(row, rev)
    vectors = [(f"{key}:{i}", text) for i, (text, _) in enumerate(chunks)]
    try:
        options.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        with original(options, did, rev).open("xb") as f:
            f.write(data)
        if managed:
            managed.progress(db, "embedding")
        with indexing(did, rev):
            embedding_tokens = Chroma(options, scope).write(key, vectors)
        if managed:
            managed.progress(db, "verifying")
        if managed and not verify_files(options, row, rev, checksum, [v[0] for v in vectors]):
            raise Unavailable
        with db.transaction():
            db.execute("DELETE FROM ai_chunks WHERE document_id=%s", (did,))
            with db.cursor() as cur:
                cur.executemany(
                    "INSERT INTO ai_chunks VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    [
                        (did, rev, i, vectors[i][0], text, Jsonb(locator), options.version)
                        for i, (text, locator) in enumerate(chunks)
                    ],
                )
            db.execute(
                "DELETE FROM ai_revision_cleanup WHERE document_id=%s AND revision=%s", (did, rev)
            )
            if row["revision"]:
                queue(db, did, row["revision"])
            result = db.execute(
                f"""UPDATE ai_documents SET status='ready',revision=%s,
                content_hash=%s,chunk_count=%s,embedding_tokens=%s,updated_at=now()
                WHERE document_id=%s
                RETURNING {FIELDS}""",
                (rev, checksum, len(chunks), embedding_tokens, did),
            ).fetchone()
            if managed:
                stored = db.execute(
                    """SELECT vector_id,ordinal,locator FROM ai_chunks
                  WHERE document_id=%s AND revision=%s ORDER BY ordinal""",
                    (did, rev),
                ).fetchall()
                if len(stored) != len(chunks) or any(
                    r["ordinal"] != i
                    or r["vector_id"] != vectors[i][0]
                    or r["locator"] != chunks[i][1]
                    for i, r in enumerate(stored)
                ):
                    raise Unavailable
                managed.publish(db, result)
            elif provider:
                db.execute(
                    """INSERT INTO ai_research_sync(document_id,provider,next_check,outcome)
                    VALUES (%s,%s,now()+interval '1 hour','imported')
                    ON CONFLICT(document_id) DO UPDATE SET provider=excluded.provider,
                    next_check=excluded.next_check,outcome=excluded.outcome""",
                    (did, provider),
                )
    except (Unavailable, OSError, psycopg.Error) as exc:
        reason = (
            "MiniLM embedding model unavailable"
            if isinstance(exc, ModelUnavailable)
            else "ChromaDB vector indexing unavailable"
            if isinstance(exc, Unavailable)
            else "Original file storage unavailable"
            if isinstance(exc, OSError)
            else "PostgreSQL indexing failed"
        )
        db.execute(
            """UPDATE ai_documents SET status='failed',error=%s WHERE document_id=%s
               AND NOT (kb_source_id IS NOT NULL AND revision>0 AND status='ready')""",
            (reason, did),
        )
        if isinstance(exc, Unavailable):
            raise
        raise Unavailable from exc
    cleanup(db, options, result)
    return result, 201 if rev == 1 else 200


def reindex(db, options, owner, did):
    lock(db, f"documents:{owner}")
    row = owned_document(db, owner, did)
    if row["kb_source_id"]:
        raise Conflict
    if row["status"] == "deleting":
        raise MissingDocument
    revision = row["revision"] or row["last_revision"]
    try:
        data = original(options, did, revision).read_bytes()
    except OSError as exc:
        raise Unavailable from exc
    if digest(data) != row["content_hash"]:
        raise Unavailable
    publication = None
    if row["source"].startswith("official/"):
        publication = provenance(db, did, revision)
        if (
            not publication
            or publication["retired_at"]
            or publication["section_sha256"] != digest(data)
        ):
            raise InvalidDocument
    return index(db, options, owner, row["source"], data, force=True, publication=publication)[0]
