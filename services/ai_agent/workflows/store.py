from time import monotonic

from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.types.json import Jsonb

from ..storage import chat
from . import review


class Missing(Exception):
    pass


def get(db, owner, wid):
    row = db.execute(
        "SELECT * FROM ai_workflows WHERE owner_id=%s AND workflow_id=%s", (owner, wid)
    ).fetchone()
    if not row:
        raise Missing
    return row


def locked(db, owner, wid):
    row = get(db, owner, wid)
    chat.lock_session(db, owner, row["session_id"])
    return get(db, owner, wid)


def begin(db, owner, payload, key):
    sid = payload.session_id
    options = payload.model_dump(
        mode="json", exclude_defaults=True, exclude={"message", "session_id"}
    )
    with db.transaction():
        seq, reply = chat.begin(db, owner, sid, payload.message, key, options)
        row = db.execute(
            "SELECT * FROM ai_workflows WHERE session_id=%s AND sequence=%s", (sid, seq)
        ).fetchone()
        if not row and not reply:
            if db.execute(
                """SELECT 1 FROM ai_workflows WHERE session_id=%s
                         AND status IN ('running','awaiting_approval')""",
                (sid,),
            ).fetchone():
                raise chat.Conflict
            row = db.execute(
                """INSERT INTO ai_workflows(owner_id,session_id,sequence,scheduled_for,step)
                           VALUES (%s,%s,%s,%s,%s) RETURNING *""",
                (
                    owner,
                    sid,
                    seq,
                    payload.scheduled_for,
                    "scheduled" if payload.scheduled_for else "plan",
                ),
            ).fetchone()
            if payload.action:
                review.propose(db, row, payload.action)
        return row, reply


def response(db, row):
    return db.execute(
        f"""SELECT {chat.MESSAGE} FROM ai_messages WHERE owner_id=%s
        AND session_id=%s AND sequence=%s AND role='assistant'""",
        (row["owner_id"], row["session_id"], row["sequence"] + 1),
    ).fetchone()


def event(db, wid, step, outcome, start, role="agent", usage=None, agent_io=None):
    # One statement keeps concurrent specialist events out of each other's transactions.
    return db.execute(
        """WITH updated AS (
           UPDATE ai_workflows SET step=%s,updated_at=now() WHERE workflow_id=%s
           RETURNING workflow_id
        ) INSERT INTO ai_workflow_events(workflow_id,step,role,outcome,duration_ms,usage,agent_io)
          SELECT workflow_id,%s,%s,%s,%s,%s,%s FROM updated
          RETURNING event_id AS id,duration_ms AS duration,outcome AS status""",
        (
            step,
            wid,
            step,
            role,
            outcome,
            int((monotonic() - start) * 1000),
            Jsonb(usage) if usage else None,
            Jsonb(agent_io) if agent_io else None,
        ),
    ).fetchone()


def listing(db, owner, status, cursor, limit, *, agent_id=None):
    return db.execute(
        """SELECT w.workflow_id,w.session_id,w.status,w.step,w.created_at,w.updated_at,
               s.agent_id,s.playground,w.scheduled_for,
               left(u.content,240) AS prompt,
               ARRAY(SELECT DISTINCT e.role FROM ai_workflow_events e
                     WHERE e.workflow_id=w.workflow_id AND e.role<>'agent') AS roles
        FROM ai_workflows w JOIN ai_sessions s USING(owner_id,session_id)
        LEFT JOIN ai_messages u ON u.session_id=w.session_id AND u.sequence=w.sequence
             AND u.owner_id=w.owner_id AND u.role='user'
        WHERE w.owner_id=%s AND (%s::text IS NULL OR w.status=%s)
        AND (%s::text IS NULL OR (s.agent_id=%s AND NOT s.playground))
        AND (%s::uuid IS NULL OR (w.created_at,w.workflow_id)<(
            SELECT created_at,workflow_id FROM ai_workflows WHERE owner_id=%s AND workflow_id=%s))
        ORDER BY w.created_at DESC,w.workflow_id DESC LIMIT %s""",
        (owner, status, status, agent_id, agent_id, cursor, owner, cursor, limit),
    ).fetchall()


def history(db, owner, wid, cursor, limit):
    get(db, owner, wid)
    return db.execute(
        """SELECT event_id,step,role,outcome,duration_ms,usage,agent_io,created_at
        FROM ai_workflow_events WHERE workflow_id=%s AND (%s::uuid IS NULL OR sequence>(
        SELECT sequence FROM ai_workflow_events WHERE workflow_id=%s AND event_id=%s))
        ORDER BY sequence LIMIT %s""",
        (wid, cursor, wid, cursor, limit),
    ).fetchall()


def delete_session(db, owner, sid):
    chat.lock_session(db, owner, sid)
    with db.transaction():
        saver = PostgresSaver(db)
        rows = db.execute(
            "SELECT workflow_id FROM ai_workflows WHERE owner_id=%s AND session_id=%s", (owner, sid)
        ).fetchall()
        for row in rows:
            saver.delete_thread(str(row["workflow_id"]))
        chat.delete(db, owner, sid)


def stop_scheduled(db, row, reason):
    with db.transaction():
        event(db, row["workflow_id"], reason, "error", monotonic())
        db.execute(
            """UPDATE ai_workflows SET status='failed',draft=NULL
               WHERE workflow_id=%s AND owner_id=%s AND scheduled_for IS NOT NULL""",
            (row["workflow_id"], row["owner_id"]),
        )
