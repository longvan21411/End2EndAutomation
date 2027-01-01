"""Owner-scoped projection of Flask access logs, linked to durable chat turns."""

import psycopg
from flask import current_app, g, request

from . import chat
from .database import connect


def record(fields):
    # Access logging must never replace a successful application response.
    try:
        if "trace_db" not in g:
            if not current_app.config["AI_DATABASE"].get("password"):
                return
            g.trace_db = connect(current_app.config["AI_DATABASE"])
        db = g.trace_db
        if db is None:
            return
        owner = g.get("trace_owner") or chat.principal(db, g.ai_subject)
        with db.transaction():
            db.execute(
                """INSERT INTO ai_request_traces
                   (request_id,owner_id,session_id,workflow_id,method,path,status_code,duration_ms)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (request_id) DO UPDATE
                   SET status_code=excluded.status_code,duration_ms=excluded.duration_ms
                   WHERE ai_request_traces.owner_id=excluded.owner_id""",
                (
                    g.request_id,
                    owner,
                    g.get("trace_session"),
                    g.get("trace_workflow"),
                    fields["method"],
                    fields["path"],
                    fields.get("status_code"),
                    fields.get("duration_ms"),
                ),
            )
            if g.get("trace_workflow") and fields["method"] == "POST" and "level" in fields:
                db.execute(
                    """INSERT INTO ai_prompt_logs
                       (request_id,workflow_id,owner_id,level,message,status_code,duration_ms,error_code)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (
                        g.request_id,
                        g.trace_workflow,
                        owner,
                        fields["level"],
                        fields["message"],
                        fields["status_code"],
                        fields["duration_ms"],
                        g.get("ai_error_code"),
                    ),
                )
            db.execute(
                """DELETE FROM ai_request_traces WHERE request_id IN
                   (SELECT request_id FROM ai_request_traces WHERE owner_id=%s
                    ORDER BY created_at DESC, request_id OFFSET 200)""",
                (owner,),
            )
    except psycopg.Error as exc:
        current_app.logger.warning("AI trace unavailable (%s)", type(exc).__name__)


def started(row):
    g.trace_session = row["session_id"]
    g.trace_workflow = row["workflow_id"]
    record({"method": request.method, "path": request.url_rule.rule})


def recent(db, owner):
    return db.execute(
        """SELECT t.request_id,t.method,t.path,t.status_code,t.duration_ms,t.created_at,
                  t.session_id,t.workflow_id,s.agent_id,s.playground,
                  s.created_at AS session_created,w.sequence AS prompt_sequence,
                  w.status,w.step,w.attempts,left(u.content,240) AS prompt,
                  u.created_at AS prompt_saved,a.created_at AS reply_saved
           FROM ai_request_traces t
           LEFT JOIN ai_sessions s USING (session_id,owner_id)
           LEFT JOIN ai_workflows w USING (workflow_id,session_id,owner_id)
           LEFT JOIN ai_messages u ON u.session_id=w.session_id AND u.sequence=w.sequence
               AND u.owner_id=w.owner_id AND u.role='user'
           LEFT JOIN ai_messages a ON a.session_id=w.session_id AND a.sequence=w.sequence+1
               AND a.owner_id=w.owner_id AND a.role='assistant'
           WHERE t.owner_id=%s ORDER BY t.created_at DESC,t.request_id LIMIT 200""",
        (owner,),
    ).fetchall()
