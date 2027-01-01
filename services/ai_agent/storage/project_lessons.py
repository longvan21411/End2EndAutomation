"""Project transaction lock serializes decisions, index updates and retry receipts."""

from uuid import uuid4

from psycopg.types.json import Jsonb

from .chat import Conflict
from .documents import MissingDocument


def get(ctx, lid):
    row = ctx.db.execute(
        """SELECT * FROM ai_project_lessons WHERE project=%s AND lesson_id=%s
        AND configuration=%s""",
        (ctx.agent.id, lid, ctx.agent.configuration_version),
    ).fetchone()
    if not row:
        raise MissingDocument
    return row


def listing(ctx, view, service=None):
    filters = {
        "approved": "state='approved' AND effective_at<=clock_timestamp() "
        "AND expires_at>clock_timestamp()",
        "queue": "state='pending' AND policy_revision=%s "
        "AND expires_at>clock_timestamp() AND proposer<>%s",
        "history": "proposer=%s OR reviewer=%s",
    }
    args = [ctx.agent.id, ctx.agent.configuration_version]
    if view == "queue":
        args.extend([ctx.revision, ctx.owner])
    if view == "history":
        args.extend([ctx.owner, ctx.owner])
    clause = filters[view]
    if service:
        clause = f"({clause}) AND applicability=%s"
        args.append(service)
    return ctx.db.execute(
        f"""SELECT * FROM ai_project_lessons WHERE project=%s AND configuration=%s
        AND ({clause}) ORDER BY effective_at DESC,lesson_id""",
        args,
    ).fetchall()


def history(ctx, lid):
    return ctx.db.execute(
        """SELECT intent,rationale,created_at,version FROM ai_project_lesson_history
        WHERE project=%s AND lesson_id=%s ORDER BY version""",
        (ctx.agent.id, lid),
    ).fetchall()


def replay(ctx, digest):
    row = ctx.db.execute(
        """SELECT lesson_id,digest,version FROM ai_project_lesson_history
        WHERE project=%s AND actor=%s AND operation_key=%s""",
        (ctx.agent.id, ctx.owner, ctx.key),
    ).fetchone()
    if row and row["digest"] != digest:
        raise Conflict
    return row


def propose(ctx, q, pin):
    lid = uuid4()
    ctx.db.execute(
        """INSERT INTO ai_project_lessons
        (project,lesson_id,configuration,policy_revision,proposer,audience,pin,
        applicability,summary,expires_at,supersedes)
        VALUES (%s,%s,%s,%s,%s,'repository',%s,%s,%s,%s,%s)""",
        (
            ctx.agent.id,
            lid,
            q.configuration_version,
            ctx.revision,
            ctx.owner,
            Jsonb(pin),
            q.applicability,
            q.summary,
            q.expires_at,
            q.supersedes,
        ),
    )
    return lid


def supersede(ctx, lid):
    if not ctx.db.execute(
        """UPDATE ai_project_lessons SET state='superseded',version=version+1
        WHERE project=%s AND lesson_id=%s AND state='approved' AND expires_at>clock_timestamp()""",
        (ctx.agent.id, lid),
    ).rowcount:
        raise Conflict


def decide(ctx, lid, q):
    state = {"approve": "approved", "reject": "rejected", "withdraw": "withdrawn"}[q.intent]
    if not ctx.db.execute(
        """UPDATE ai_project_lessons SET state=%s,version=version+1,
        reviewer=CASE WHEN %s THEN reviewer ELSE %s END,
        effective_at=CASE WHEN %s THEN clock_timestamp() ELSE effective_at END
        WHERE project=%s AND lesson_id=%s AND version=%s AND expires_at>clock_timestamp()""",
        (
            state,
            q.intent == "withdraw",
            ctx.owner,
            q.intent == "approve",
            ctx.agent.id,
            lid,
            q.expected_version,
        ),
    ).rowcount:
        raise Conflict


def record(ctx, lid, q, digest, version):
    ctx.db.execute(
        """INSERT INTO ai_project_lesson_history
        (project,lesson_id,version,actor,operation_key,digest,intent,rationale)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
        (
            ctx.agent.id,
            lid,
            version,
            ctx.owner,
            ctx.key,
            digest,
            q.intent,
            getattr(q, "rationale", ""),
        ),
    )
