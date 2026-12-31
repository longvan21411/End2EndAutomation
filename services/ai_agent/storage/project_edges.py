"""Append-only reviewed cross-domain relationships."""

from .chat import Conflict


def version(ctx, source, target):
    return ctx.db.execute(
        """SELECT coalesce(max(revision),0) AS revision FROM ai_project_edges
        WHERE project=%s AND source_key=%s AND target_key=%s""",
        (ctx.agent.id, source, target),
    ).fetchone()["revision"]


def save(ctx, q, decision):
    if version(ctx, q.source, q.target) != q.expected_revision:
        raise Conflict
    ctx.db.execute(
        """INSERT INTO ai_project_edges
        (project,source_key,target_key,revision,configuration,pin_digest,decision_id,outcome,rationale)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (
            ctx.agent.id,
            q.source,
            q.target,
            q.expected_revision + 1,
            q.configuration_version,
            q.digest,
            decision,
            q.outcome,
            q.rationale,
        ),
    )


def current(ctx, keys):
    return ctx.db.execute(
        """SELECT DISTINCT ON (source_key,target_key)
        source_key,target_key,revision,configuration,pin_digest,outcome,created_at,decision_id
        FROM ai_project_edges WHERE project=%s AND source_key=ANY(%s) AND target_key=ANY(%s)
        ORDER BY source_key,target_key,revision DESC LIMIT 513""",
        (ctx.agent.id, keys, keys),
    ).fetchall()
