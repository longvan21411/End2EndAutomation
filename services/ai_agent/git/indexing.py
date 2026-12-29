"""Publish immutable repository snapshots only after all vectors have been verified."""

from collections import Counter
from hashlib import sha256
from pathlib import PurePosixPath
from time import monotonic

from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict

from ..rag import embeddings, ingest
from ..storage import meter
from . import parser
from .policy import permits
from .providers import Oversized, Unavailable

SKILL = "git_repository_index"
EMBEDDING = embeddings.MODEL_NAME + ":" + embeddings.SHA256


class IndexRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ref: str


class Busy(Exception):
    pass


class Limit(Exception):
    pass


def status(db, p):
    return db.execute(
        """SELECT job_id,ref,sha,parser,embedding,state,counts,error,started_at,finished_at,
        (SELECT sum(total_tokens)::bigint FROM ai_agent_token_usage u
          WHERE u.git_job_id=j.job_id) tokens
        FROM ai_git_index_jobs j WHERE repository_id=%s AND revision=%s
        AND state <> 'retired' ORDER BY (state='running') DESC,
        (state='ready') DESC,started_at DESC LIMIT 60""",
        (p.repository_id, p.revision),
    ).fetchall()


def retire(db, rid, ref=None):
    jobs = db.execute(
        """UPDATE ai_git_index_jobs SET state='retired'
        WHERE repository_id=%s AND (%s::text IS NULL OR ref=%s) AND state='ready'
        RETURNING job_id""",
        (rid, ref, ref),
    ).fetchall()
    for job in jobs:
        db.execute("DELETE FROM ai_git_files WHERE job_id=%s", (job["job_id"],))


def cleanup(db, rid, store):
    # A failed delete is retried on the next run. Only ready SQL rows authorize reads.
    for row in db.execute(
        """SELECT job_id FROM ai_git_index_jobs
        WHERE repository_id=%s AND state IN ('failed','retired') AND NOT cleaned""",
        (rid,),
    ):
        try:
            store.remove(str(row["job_id"]))
        except ingest.Unavailable:
            return
        db.execute("UPDATE ai_git_index_jobs SET cleaned=true WHERE job_id=%s", (row["job_id"],))


def scan(adapter, p, sha, counts, deadline):
    pending = [""]
    while pending:
        for path, directory in adapter.tree(sha, pending.pop()):
            counts["entries"] += 1
            if counts["entries"] > 10000 or monotonic() > deadline:
                raise Limit
            if not permits(p, path, directory):
                counts["outside policy or sensitive path"] += 1
            elif parser.GENERATED.search(path):
                counts["generated or vendor"] += 1
            elif directory:
                pending.append(path)
            elif PurePosixPath(path).suffix.lower() not in parser.GRAMMARS.keys() | parser.CONFIG:
                counts["unsupported"] += 1
            else:
                try:
                    raw = adapter.file(sha, path)
                except Oversized:
                    counts["oversized"] += 1
                    continue
                counts["bytes"] += len(raw)
                if counts["bytes"] > 8 * 1024 * 1024 or len(raw) > 262144:
                    raise Limit
                file, reason = parser.parse(path, raw)
                if reason:
                    counts[reason] += 1
                    continue
                counts["files"] += 1
                counts["symbols"] += len(file["symbols"])
                counts["chunks"] += len(file["chunks"])
                counts[file["mode"]] += 1
                if counts["chunks"] > ingest.MAX_CHUNKS:
                    raise Limit
                yield file


def publish(db, p, ref, job, files, counts):
    with db.transaction():
        if not db.execute(
            """SELECT 1 FROM ai_git_repositories
            WHERE repository_id=%s AND revision=%s AND status='connected' FOR UPDATE""",
            (p.repository_id, p.revision),
        ).fetchone():
            raise Unavailable
        retire(db, p.repository_id, ref)
        with db.cursor() as cur:
            for file in files:
                fid = cur.execute(
                    """INSERT INTO ai_git_files
                    (job_id,path,content_hash,bytes,language,parse_mode,imports)
                    VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING file_id""",
                    (
                        job,
                        file["path"],
                        file["content_hash"],
                        file["bytes"],
                        file["language"],
                        file["mode"],
                        file["imports"],
                    ),
                ).fetchone()["file_id"]
                cur.executemany(
                    "INSERT INTO ai_git_symbols VALUES (%s,%s,%s,%s,%s)",
                    [(fid, *symbol) for symbol in file["symbols"]],
                )
                cur.executemany(
                    "INSERT INTO ai_git_chunks VALUES (%s,%s,%s,%s,%s,%s)",
                    [
                        (key, fid, i, *chunk)
                        for i, (key, chunk) in enumerate(
                            zip(file["ids"], file["chunks"], strict=True)
                        )
                    ],
                )
        db.execute(
            """UPDATE ai_git_index_jobs SET state='ready',counts=%s,finished_at=now()
            WHERE job_id=%s""",
            (Jsonb(counts), job),
        )


def chunk_id(job, sha, path, ordinal, start, end, text):
    locator = f"{job}:{sha}:{path}:{ordinal}:{start}:{end}:{text}"
    return sha256(locator.encode()).hexdigest()


def vector_ids(store, key):
    return set(
        store.post(store.collection() + "/get", where={"revision_key": str(key)}, include=[])["ids"]
    )


def reusable(db, p, ref):
    # Only the same policy, ref, parser and embedding model may supply vectors.
    return {
        r["content"]: r["vector_id"]
        for r in db.execute(
            """
        SELECT content,vector_id,job_id,sha,path,ordinal,line_start,line_end
        FROM ai_git_chunks JOIN ai_git_files USING(file_id)
        JOIN ai_git_index_jobs USING(job_id) WHERE repository_id=%s AND revision=%s
        AND ref=%s AND state='ready' AND parser=%s AND embedding=%s ORDER BY vector_id""",
            (p.repository_id, p.revision, ref, parser.VERSION, EMBEDDING),
        )
        if r["vector_id"]
        == chunk_id(
            r["job_id"],
            r["sha"],
            r["path"],
            r["ordinal"],
            r["line_start"],
            r["line_end"],
            r["content"],
        )
    }


def copy_vectors(store, job, batch, cache):
    keys = list({cache[text] for _, text in batch if text in cache})
    if not keys:
        return batch
    path = store.collection()
    rows = store.post(path + "/get", ids=keys, include=["embeddings"])
    found = dict(zip(rows["ids"], rows["embeddings"] or [], strict=True))
    ids = [key for key, text in batch if cache.get(text) in found]
    if ids:
        store.post(
            path + "/upsert",
            ids=ids,
            embeddings=[found[cache[text]] for _, text in batch if cache.get(text) in found],
            metadatas=[{"revision_key": str(job)} for _ in ids],
        )
        if set(store.post(path + "/get", ids=ids, include=[])["ids"]) != set(ids):
            raise ingest.Unavailable
    return [(key, text) for key, text in batch if key not in ids]


def build(db, options, project, owner, request_id, ref, authorize, *, lease=None):
    p, adapter = authorize()
    rid = p.repository_id
    lock = "hashtextextended(%s, 7)"
    if not db.execute(f"SELECT pg_try_advisory_lock({lock}) AS acquired", (str(rid),)).fetchone()[
        "acquired"
    ]:
        raise Busy
    store = embeddings.Chroma(options, "git_source_code")
    try:
        db.execute(
            """UPDATE ai_git_index_jobs SET state='failed',error='Interrupted',finished_at=now()
            WHERE repository_id=%s AND state='running'""",
            (rid,),
        )
        cleanup(db, rid, store)
        sha = adapter.resolve(ref)
        previous = db.execute(
            """SELECT job_id FROM ai_git_index_jobs WHERE repository_id=%s
            AND revision=%s AND ref=%s AND sha=%s AND parser=%s AND embedding=%s
            AND state='ready'""",
            (rid, p.revision, ref, sha, parser.VERSION, EMBEDDING),
        ).fetchone()
        if previous:
            key = str(previous["job_id"])
            try:
                actual = vector_ids(store, key)
            except ingest.Unavailable:
                raise Unavailable from None
            expected = db.execute(
                """SELECT vector_id FROM ai_git_chunks
                JOIN ai_git_files USING(file_id) WHERE job_id=%s""",
                (key,),
            ).fetchall()
            if actual == {r["vector_id"] for r in expected}:
                if authorize()[0] != p:
                    raise Unavailable
                if lease:
                    with db.transaction():
                        lease.checkpoint(key, len(expected), True)
                return {"job_id": key, "reused": True}
        job = db.execute(
            """INSERT INTO ai_git_index_jobs
            (project,repository_id,revision,ref,sha,actor,request_id,parser,embedding,state)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'running') RETURNING job_id""",
            (project, rid, p.revision, ref, sha, owner, request_id, parser.VERSION, EMBEDDING),
        ).fetchone()["job_id"]
        counts = Counter(files=0, chunks=0, symbols=0, verified=0)
        deadline = monotonic() + 120

        def progress():
            if lease:
                lease.checkpoint(job, counts["verified"])
            db.execute(
                "UPDATE ai_git_index_jobs SET counts=%s WHERE job_id=%s", (Jsonb(counts), job)
            )
            if monotonic() > deadline:
                raise Limit

        try:
            files = []
            vectors = []
            for file in scan(adapter, p, sha, counts, deadline):
                files.append(file)
                file["ids"] = []
                for i, (start, end, text) in enumerate(file["chunks"]):
                    key = chunk_id(job, sha, file["path"], i, start, end, text)
                    vectors.append((key, text))
                    file["ids"].append(key)
                if len(files) % 20 == 0:
                    progress()
            progress()
            cache = reusable(db, p, ref) if lease else {}
            for offset in range(0, len(vectors), 32):
                batch = vectors[offset : offset + 32]
                missing = copy_vectors(store, job, batch, cache)
                if lease:
                    counts["reused"] = counts.get("reused", 0) + len(batch) - len(missing)
                if missing:
                    with meter.collect(db, owner, request_id, SKILL, role="git", git_job=job):
                        store.write(str(job), missing)
                counts["verified"] += len(batch)
                progress()
            if vectors and vector_ids(store, job) != {key for key, _ in vectors}:
                raise ingest.Unavailable
            current, live = authorize()
            if current != p or counts["verified"] != counts["chunks"]:
                raise Unavailable
            if live.resolve(ref) != sha:
                raise Unavailable
            with db.transaction():
                if lease:
                    lease.checkpoint(job, counts["verified"], True)
                publish(db, p, ref, job, files, counts)
        except Exception as exc:
            reason = "Repository access or storage failure"
            if isinstance(exc, Limit):
                reason = "Snapshot exceeds indexing limits"
            elif isinstance(exc, ingest.ModelUnavailable):
                reason = "MiniLM unavailable"
            elif isinstance(exc, ingest.Unavailable):
                reason = "Vector write or verification failed"
            db.execute(
                """UPDATE ai_git_index_jobs SET state='failed',error=%s,counts=%s,finished_at=now()
                WHERE job_id=%s""",
                (reason, Jsonb(counts), job),
            )
            raise Unavailable from None
        finally:
            cleanup(db, rid, store)
        return {"job_id": job, "reused": False}
    finally:
        db.execute(f"SELECT pg_advisory_unlock({lock})", (str(rid),))
