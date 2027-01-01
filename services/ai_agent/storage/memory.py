"""Explicitly saved user excerpts. PostgreSQL controls visibility even during outages."""

from observability import ai

from ..rag.embeddings import Chroma, embed
from ..rag.ingest import Unavailable
from ..rag.retrieve import SearchResults
from .chat import lock


class Ineligible(Exception):
    pass


def enabled(db, owner):
    return db.execute(
        "SELECT memory_enabled FROM ai_principals WHERE owner_id=%s", (owner,)
    ).fetchone()["memory_enabled"]


def sync(db, options, owner):
    # Serialize external writes with opt-out and session deletion across workers.
    lock(db, f"memory:{owner}")
    rows = db.execute(
        """SELECT vector_id,kind,m.content FROM ai_memory_entries e
        LEFT JOIN ai_messages m USING(owner_id,message_id)
        WHERE e.owner_id=%s AND (NOT ready OR e.message_id IS NULL)
        ORDER BY e.message_id NULLS FIRST""",
        (owner,),
    ).fetchall()
    for row in rows:
        key = row["vector_id"]
        client = Chroma(options, row["kind"])
        try:
            if row["content"] is None:
                client.remove(key)
                db.execute("DELETE FROM ai_memory_entries WHERE vector_id=%s", (key,))
            else:
                client.write(key, [(key, row["content"])])
                db.execute("UPDATE ai_memory_entries SET ready=true WHERE vector_id=%s", (key,))
        except Unavailable:
            return False
    return True


def configure(db, options, owner, value):
    lock(db, f"memory:{owner}")
    with db.transaction():
        db.execute("UPDATE ai_principals SET memory_enabled=%s WHERE owner_id=%s", (value, owner))
        if not value:
            db.execute("UPDATE ai_memory_entries SET message_id=NULL WHERE owner_id=%s", (owner,))
    return sync(db, options, owner)


def save(db, options, owner, mid, kind):
    lock(db, f"memory:{owner}")
    if (
        not enabled(db, owner)
        or not db.execute(
            """
        SELECT 1 FROM ai_messages u JOIN ai_messages a
          ON a.session_id=u.session_id AND a.sequence=u.sequence+1
        JOIN ai_sessions s ON s.session_id=u.session_id AND s.agent_id='general'
          AND NOT s.playground
        WHERE u.owner_id=%s AND u.message_id=%s AND u.role='user'
          AND a.role='assistant' AND length(u.content)<=500""",
            (owner, mid),
        ).fetchone()
    ):
        raise Ineligible
    key = f"{kind}:{owner}:{mid}"
    db.execute(
        """INSERT INTO ai_memory_entries(vector_id,owner_id,message_id,kind)
        VALUES (%s,%s,%s,%s) ON CONFLICT (vector_id) DO UPDATE
        SET message_id=excluded.message_id,approved_at=now(),ready=false""",
        (key, owner, mid, kind),
    )
    return sync(db, options, owner)


def active(db, owner, kind):
    return db.execute(
        """SELECT vector_id,message_id FROM ai_memory_entries JOIN ai_principals USING(owner_id)
        WHERE owner_id=%s AND memory_enabled AND ready AND kind=%s AND message_id IS NOT NULL""",
        (owner, kind),
    ).fetchall()


@ai.retrieval("memory")
def recall(db, options, owner, kind, query, k):
    keys = [r["vector_id"] for r in active(db, owner, kind)]
    if not keys:
        return SearchResults()
    vector = embed([query])[0]
    hits = list(Chroma(options, kind).query(keys, vector, k))
    matches = [key for key, d in hits if 0 <= d <= options.max_distance]
    if not matches:
        return SearchResults((), len(vector), len(hits))
    rows = db.execute(
        """SELECT vector_id,message_id,session_id,content
        FROM ai_memory_entries JOIN ai_principals USING(owner_id)
        JOIN ai_messages USING(owner_id,message_id)
        WHERE owner_id=%s AND memory_enabled AND ready AND kind=%s AND vector_id=ANY(%s)""",
        (owner, kind, matches),
    )
    current = {r["vector_id"]: r for r in rows}
    return SearchResults(
        [
            {
                "excerpt": current[key]["content"],
                "citation": {
                    "kind": kind,
                    "message_id": str(current[key]["message_id"]),
                    "session_id": str(current[key]["session_id"]),
                },
            }
            for key in matches
            if key in current
        ],
        len(vector),
        len(hits),
    )
