"""Owner-scoped aggregates and drill-down for the token dashboard."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..agents.skills import SYSTEM
from ..workflows import store


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: date | None = None
    end: date | None = None
    role: str | None = None
    provider: Literal["BMF", "MiniLM"] | None = None
    session: UUID | None = None
    model: str | None = Field(default=None, max_length=512)
    status: Literal["completed", "failed", "rejected", "awaiting_approval", "running"] | None = None
    availability: Literal["measured", "unavailable", "step", "historical"] | None = None
    page: int = Field(default=0, ge=0, le=1000000)
    export: bool = False
    prompts: bool = False
    after: tuple[datetime, UUID] | None = None

    @field_validator("role")
    @classmethod
    def registered(cls, value):
        if value is not None and value not in SYSTEM:
            raise ValueError("Unknown system agent")
        return value


def filtered(owner, q):
    conditions = ["u.owner_id=%s"]
    args = [owner]
    for condition, value in (
        ("u.created_at >= %s", q.start),
        ("u.created_at < %s::date + 1", q.end),
        ("u.provider=%s", q.provider),
        ("u.agent_role=%s", q.role),
        ("u.model=%s", q.model),
        ("w.session_id=%s", q.session),
        ("w.status=%s", q.status),
    ):
        if value is not None:
            conditions.append(condition)
            args.append(value)
    if q.availability:
        conditions.append(
            {
                "measured": "u.total_tokens IS NOT NULL AND u.usage_source IN ('provider','local')",
                "unavailable": "u.total_tokens IS NULL",
                "step": "u.usage_source='step'",
                "historical": "u.usage_source='historical'",
            }[q.availability]
        )
    return (
        """SELECT u.*, w.session_id,w.status AS workflow_status,w.sequence
        FROM ai_agent_token_usage u LEFT JOIN ai_workflows w USING(workflow_id,owner_id)
        WHERE """
        + " AND ".join(conditions),
        args,
    )


METRICS = """
    (sum(total_tokens) FILTER (WHERE workflow_id IS NOT NULL))::bigint AS workflow_tokens,
    count(*) AS records, count(DISTINCT event_id) AS executions,
    count(DISTINCT workflow_id) AS workflows,
    count(DISTINCT workflow_id) FILTER (WHERE total_tokens IS NOT NULL
        AND usage_source <> 'step') AS measured_workflows,
    count(*) FILTER (WHERE usage_source IN ('provider','local')) AS calls,
    count(total_tokens) FILTER (WHERE usage_source IN ('provider','local')) AS measured,
    count(*) FILTER (WHERE total_tokens IS NULL) AS missing,
    count(*) FILTER (WHERE usage_source='historical') AS historical,
    sum(input_tokens)::bigint AS input,sum(output_tokens)::bigint AS output,
    sum(total_tokens)::bigint AS total
"""


def agent_usage(db, owner, agent_id):
    # Join only through the owning workflow. A document may serve several projects.
    return db.execute(
        f"""WITH scoped AS (
            SELECT u.* FROM ai_agent_token_usage u
            JOIN ai_workflows w USING (owner_id,workflow_id)
            JOIN ai_sessions s USING (owner_id,session_id)
            WHERE u.owner_id=%s AND s.agent_id=%s AND NOT s.playground
        )
        SELECT agent_role,provider,{METRICS} FROM scoped
        GROUP BY agent_role,provider ORDER BY provider,total DESC NULLS LAST,agent_role""",
        (owner, agent_id),
    ).fetchall()


def report(db, owner, q):
    source, args = filtered(owner, q)
    if q.export:
        # A new request arriving between export batches must not repeat earlier rows.
        if q.after:
            source += " AND (u.created_at,u.usage_id)<(%s,%s)"
            args.extend(q.after)
        rows = db.execute(
            source + " ORDER BY u.created_at DESC,u.usage_id DESC LIMIT 1001", args
        ).fetchall()
        after = None
        if len(rows) > 1000:
            last = rows[999]
            after = [last["created_at"].isoformat(), last["usage_id"]]
        return {"rows": rows[:1000], "after": after}
    # Only the paged results and the ten highest totals need message text.
    groups = db.execute(
        f"""
        WITH scoped AS ({source}), buckets AS (
          SELECT *,created_at::date AS day,extract(hour FROM created_at)::int AS hour FROM scoped)
        SELECT provider,agent_role,model,day::text,hour,
            grouping(agent_role,model,day,hour) AS kind,{METRICS}
        FROM buckets GROUP BY GROUPING SETS ((provider),(provider,agent_role),
            (provider,model),(provider,day),(provider,hour))
        ORDER BY day,hour""",
        args,
    ).fetchall()
    summary = {15: "totals", 7: "agents", 11: "models", 13: "days", 14: "hours"}
    result = {key: [] for key in summary.values()}
    for group in groups:
        result[summary[group.pop("kind")]].append(group)
    if q.prompts:
        result["turns"] = db.execute(
            f"""WITH scoped AS ({source}), turns AS (
                SELECT workflow_id,session_id,sequence,max(created_at) AS latest,
                    count(*) OVER () AS records,
                    (sum(total_tokens) FILTER (WHERE provider='BMF'))::bigint AS bmf,
                    (sum(total_tokens) FILTER (WHERE provider='MiniLM'))::bigint AS embedding,
                    count(*) FILTER (WHERE total_tokens IS NULL) AS missing
                FROM scoped WHERE workflow_id IS NOT NULL
                GROUP BY workflow_id,session_id,sequence
                ORDER BY latest DESC,workflow_id LIMIT 25 OFFSET %s)
            SELECT t.*,left(m.content,240) AS prompt,left(a.content,240) AS reply
            FROM turns t JOIN ai_messages m USING(session_id,sequence)
            LEFT JOIN ai_messages a ON a.session_id=t.session_id AND a.sequence=t.sequence+1
            ORDER BY latest DESC,workflow_id""",
            [*args, q.page * 25],
        ).fetchall()
    result["rows"] = db.execute(
        f"""
        WITH page AS ({source} ORDER BY u.created_at DESC,u.usage_id LIMIT 25 OFFSET %s)
        SELECT p.*,m.message_id,left(m.content,240) AS prompt,e.outcome,
          e.duration_ms AS step_ms,e.agent_io
        FROM page p LEFT JOIN ai_messages m USING(session_id,sequence,owner_id)
        LEFT JOIN ai_workflow_events e ON e.event_id=p.event_id
        ORDER BY p.created_at DESC,p.usage_id""",
        [*args, q.page * 25],
    ).fetchall()
    result["prompts"] = db.execute(
        f"""
        WITH scoped AS ({source}), ranked AS (
          SELECT workflow_id,session_id,sequence,provider,sum(total_tokens)::bigint AS total,
            row_number() OVER (PARTITION BY provider ORDER BY sum(total_tokens) DESC,
                workflow_id) AS position
          FROM scoped WHERE workflow_id IS NOT NULL
          GROUP BY workflow_id,session_id,sequence,provider HAVING sum(total_tokens)>0)
        SELECT r.*,left(m.content,100) AS prompt FROM ranked r
        JOIN ai_messages m USING(session_id,sequence) WHERE position<=10 ORDER BY r.total DESC""",
        args,
    ).fetchall()
    result["model_options"] = [
        r["model"]
        for r in db.execute(
            "SELECT DISTINCT model FROM ai_agent_token_usage "
            "WHERE owner_id=%s AND model IS NOT NULL ORDER BY model",
            (owner,),
        )
    ]
    return result


def detail(db, owner, identifier):
    row = db.execute(
        """SELECT w.workflow_id,w.session_id,w.status,w.attempts,s.agent_id,s.playground,
        m.message_id,m.content AS prompt,a.content AS answer
        FROM ai_workflows w JOIN ai_sessions s USING(owner_id,session_id)
        JOIN ai_messages m USING(owner_id,session_id,sequence)
        LEFT JOIN ai_messages a ON a.session_id=w.session_id AND a.sequence=w.sequence+1
        WHERE w.owner_id=%s AND (w.workflow_id=%s OR a.message_id=%s OR m.message_id=%s)""",
        (owner, identifier, identifier, identifier),
    ).fetchone()
    if not row:
        raise store.Missing
    row["events"] = store.history(db, owner, row["workflow_id"], None, 100)
    row["rows"] = db.execute(
        """SELECT u.*,e.outcome,e.duration_ms AS step_ms,e.agent_io
        FROM ai_agent_token_usage u LEFT JOIN ai_workflow_events e USING(event_id)
        WHERE u.owner_id=%s AND u.workflow_id=%s ORDER BY e.sequence,u.created_at""",
        (owner, row["workflow_id"]),
    ).fetchall()
    row["requests"] = db.execute(
        """SELECT request_id,status_code FROM ai_prompt_logs
        WHERE owner_id=%s AND workflow_id=%s ORDER BY created_at DESC""",
        (owner, row["workflow_id"]),
    ).fetchall()
    return row
