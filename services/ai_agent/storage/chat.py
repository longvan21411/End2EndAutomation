from psycopg.types.json import Jsonb

SESSION = "session_id, agent_id, configuration_version, title, created_at, updated_at"
MESSAGE = "message_id, role, content, created_at, model, usage, citations, tools_used, retrieval"


class MissingSession(Exception):
    pass


class Conflict(Exception):
    pass


def principal(db, subject):
    params = (subject,)
    select = "SELECT owner_id FROM ai_principals WHERE issuer='configured-token' AND subject=%s"
    row = db.execute(select, params).fetchone()
    if not row:
        db.execute("INSERT INTO ai_principals(subject) VALUES (%s) ON CONFLICT DO NOTHING", params)
        row = db.execute(select, params).fetchone()
    return row["owner_id"]


def create(db, owner, title, agent_id="general", version="general", configuration_version=None):
    return db.execute(
        "INSERT INTO ai_sessions(owner_id,title,agent_id,agent_version,configuration_version) "
        f"VALUES (%s,%s,%s,%s,%s) RETURNING {SESSION}",
        (owner, title, agent_id, version, configuration_version),
    ).fetchone()


def sessions(db, owner, cursor, limit, *, agent_id=None):
    return db.execute(
        f"""
        SELECT {SESSION} FROM ai_sessions WHERE owner_id=%s AND NOT playground
        AND (%s::text IS NULL OR agent_id=%s)
        AND (%s::uuid IS NULL OR (updated_at, session_id) < (
            SELECT updated_at, session_id FROM ai_sessions WHERE owner_id=%s AND session_id=%s))
        ORDER BY updated_at DESC, session_id DESC LIMIT %s
    """,
        (owner, agent_id, agent_id, cursor, owner, cursor, limit),
    ).fetchall()


def check_history(db, owner, sid):
    if db.execute(
        """SELECT 1 FROM ai_messages m CROSS JOIN LATERAL jsonb_array_elements(m.citations) c
           LEFT JOIN ai_documents d ON d.document_id::text=c->>'document_id'
           WHERE m.owner_id=%s AND m.session_id=%s
           AND (d.kb_source_id IS NOT NULL OR c->>'managed_url'='true')
           AND (ai_kb_visible(d.document_id) IS NOT TRUE OR d.revision::text<>c->>'revision'
                OR d.owner_id IS DISTINCT FROM m.owner_id OR d.kb_source_id IS NULL
                OR d.source IS DISTINCT FROM c->>'source'
                OR NOT EXISTS (SELECT FROM ai_chunks ch WHERE ch.document_id=d.document_id
                    AND ch.revision=d.revision AND ch.ordinal::text=c->>'chunk_id'
                    AND c @> ch.locator)) LIMIT 1""",
        (owner, sid),
    ).fetchone():
        raise Conflict


def session(db, owner, sid):
    row = db.execute(
        f"SELECT {SESSION} FROM ai_sessions WHERE owner_id=%s AND session_id=%s", (owner, sid)
    ).fetchone()
    if not row:
        raise MissingSession
    return row


def messages(db, owner, sid, cursor, limit):
    return db.execute(
        f"""
        SELECT {MESSAGE} FROM ai_messages WHERE owner_id=%s AND session_id=%s
        AND (%s::uuid IS NULL OR sequence > (
            SELECT sequence FROM ai_messages WHERE owner_id=%s AND session_id=%s AND message_id=%s))
        ORDER BY sequence LIMIT %s
    """,
        (owner, sid, cursor, owner, sid, cursor, limit),
    ).fetchall()


def lock(db, resource):
    # Session-level locks last through inference and release on connection close, even on errors.
    if not db.execute(
        "SELECT pg_try_advisory_lock(hashtextextended(%s,0)) AS acquired", (resource,)
    ).fetchone()["acquired"]:
        raise Conflict


def lock_session(db, owner, sid):
    session(db, owner, sid)
    lock(db, str(sid))
    session(db, owner, sid)  # deletion could have won the race


def delete(db, owner, sid):
    lock_session(db, owner, sid)
    db.execute("DELETE FROM ai_sessions WHERE owner_id=%s AND session_id=%s", (owner, sid))


def history(db, owner, sid):
    check_history(db, owner, sid)
    pairs = db.execute(
        """
        SELECT u.content AS question, a.content AS answer FROM ai_messages u
        JOIN ai_messages a ON a.session_id=u.session_id AND a.sequence=u.sequence+1
        WHERE u.owner_id=%s AND u.session_id=%s AND u.role='user' AND a.role='assistant'
        ORDER BY u.sequence DESC LIMIT 6
    """,
        (owner, sid),
    ).fetchall()
    remaining = 16000
    result = []
    for pair in pairs:
        remaining -= len(pair["question"]) + len(pair["answer"])
        if remaining < 0:
            break
        result[0:0] = [("human", pair["question"]), ("ai", pair["answer"])]
    return result


def begin(db, owner, sid, message, key, options):
    lock_session(db, owner, sid)
    if key:
        lock(db, f"{owner}:{key}")
    with db.transaction():
        last = db.execute(
            """
            SELECT coalesce(max(sequence),0) AS seq FROM ai_messages
            WHERE owner_id=%s AND session_id=%s
        """,
            (owner, sid),
        ).fetchone()["seq"]
        if key:
            db.execute(
                """UPDATE ai_messages SET request_key=NULL, expires_at=NULL
                WHERE owner_id=%s AND request_key=%s AND expires_at<=now()""",
                (owner, key),
            )
            prior = db.execute(
                """SELECT session_id, sequence, content, retrieval_options FROM ai_messages
                WHERE owner_id=%s AND request_key=%s""",
                (owner, key),
            ).fetchone()
            if prior:
                if (
                    prior["session_id"] != sid
                    or prior["content"] != message
                    or prior["retrieval_options"] != options
                ):
                    raise Conflict
                seq = prior["sequence"]
                reply = db.execute(
                    f"""SELECT {MESSAGE} FROM ai_messages
                    WHERE owner_id=%s AND session_id=%s AND sequence=%s AND role='assistant'""",
                    (owner, sid, seq + 1),
                ).fetchone()
                if not reply and seq != last:
                    raise Conflict
                return seq, reply
        db.execute(
            """INSERT INTO ai_messages
            (owner_id,session_id,sequence,role,content,request_key,expires_at,retrieval_options)
            VALUES (%s,%s,%s,'user',%s,%s,now()+interval '24 hours',%s)""",
            (owner, sid, last + 1, message, key, Jsonb(options)),
        )
        # Agent switches create a session before the first prompt exists.
        # Explicit action proposals must never rename the session before approval.
        if last == 0 and not options.get("action"):
            db.execute(
                """UPDATE ai_sessions SET title=%s
                WHERE owner_id=%s AND session_id=%s AND title='New chat'""",
                (message[:70], owner, sid),
            )
        touch(db, owner, sid)
        return last + 1, None


def touch(db, owner, sid):
    db.execute(
        "UPDATE ai_sessions SET updated_at=now() WHERE owner_id=%s AND session_id=%s", (owner, sid)
    )


def finish(db, owner, sid, seq, result):
    with db.transaction():
        row = db.execute(
            f"""INSERT INTO ai_messages
            (owner_id,session_id,sequence,role,content,model,usage,tools_used,citations,retrieval)
            VALUES (%s,%s,%s,'assistant',%s,%s,%s,%s,%s,%s) RETURNING {MESSAGE}""",
            (
                owner,
                sid,
                seq + 1,
                result["answer"],
                result["model"],
                Jsonb(result["usage"]) if result["usage"] else None,
                Jsonb(result["tools_used"]),
                Jsonb(result.get("citations", [])),
                Jsonb(result.get("retrieval", {})),
            ),
        ).fetchone()
        touch(db, owner, sid)
        return row
