"""Read each fact at its original grain. Never multiply usage by trace or event joins."""

from .chat import Conflict

# A workflow is not evidence for a specific build. Only confirmed plan inputs carry
# that binding. Attempts use their original request trace for time attribution.
SOURCE = """
WITH sessions AS (
    SELECT s.session_id FROM ai_sessions s
    LEFT JOIN ai_req_session_profiles p ON p.session_id=s.session_id AND p.project=s.agent_id
    WHERE s.owner_id=%(owner)s AND s.agent_id=%(project)s AND NOT s.playground
      AND s.configuration_version=%(version)s AND s.project_revision=%(revision)s
      AND (%(profile)s::int IS NULL OR p.revision=%(profile)s::int)
), workflows AS (
    SELECT w.workflow_id,w.status,w.created_at FROM ai_workflows w JOIN sessions USING(session_id)
    WHERE w.owner_id=%(owner)s AND %(build)s::text IS NULL
), attempts AS (
    SELECT a.usage_id,a.attempt,a.status,a.request_id,t.receipt,r.created_at,r.duration_ms
    FROM ai_project_attempts a JOIN ai_project_plans p ON p.id=a.plan
    JOIN ai_project_tasks t USING(plan,role)
    JOIN sessions s ON s.session_id=(p.spec#>>'{request,session_id}')::uuid
    LEFT JOIN ai_request_traces r ON r.request_id=a.request_id AND r.owner_id=p.owner_id
    WHERE p.owner_id=%(owner)s AND p.project=%(project)s AND p.revision=%(revision)s
      AND (%(build)s::text IS NULL OR
          (p.spec#>>'{request,coverage,build}')=%(build)s::text)
      AND (%(profile)s::int IS NULL OR
          (p.spec#>>'{request,profile_revision}')::int=%(profile)s::int)
), facts AS (
    SELECT 'workflow' kind,workflow_id::text id,created_at,status,
        NULL::text request_id,workflow_id,NULL::float duration_ms,NULL::bigint total_tokens,
        NULL::text usage_source,NULL::text provider,NULL::int attempt
    FROM workflows
    UNION ALL
    SELECT 'event',e.event_id::text,e.created_at,e.outcome,NULL,e.workflow_id,
        e.duration_ms,NULL,NULL,NULL,NULL
    FROM ai_workflow_events e JOIN workflows USING(workflow_id)
    UNION ALL
    SELECT 'attempt',receipt::text,created_at,status,request_id,NULL,duration_ms,
        NULL,NULL,NULL,attempt FROM attempts
    UNION ALL
    SELECT 'trace',r.request_id,r.created_at,r.status_code::text,r.request_id,
        r.workflow_id,r.duration_ms,NULL,NULL,NULL,NULL
    FROM ai_request_traces r JOIN workflows USING(workflow_id)
    WHERE r.owner_id=%(owner)s
    UNION ALL
    SELECT 'usage',u.usage_id::text,u.created_at,u.status,NULL,
        coalesce(u.workflow_id,e.workflow_id),
        u.duration_ms,u.total_tokens,u.usage_source,u.provider,u.attempt
    FROM ai_agent_token_usage u LEFT JOIN ai_workflow_events e USING(event_id)
    WHERE u.owner_id=%(owner)s
      AND (u.workflow_id IS NULL OR e.workflow_id IS NULL OR u.workflow_id=e.workflow_id)
      AND (coalesce(u.workflow_id,e.workflow_id) IN (SELECT workflow_id FROM workflows)
           OR (u.workflow_id IS NULL AND e.workflow_id IS NULL
               AND u.usage_id IN (SELECT usage_id FROM attempts)))
)
SELECT * FROM facts WHERE (created_at>=%(start)s::date AND created_at<%(end)s::date)
    OR created_at IS NULL
ORDER BY created_at,kind,id,attempt LIMIT 10001
"""


def facts(ctx, q):
    rows = ctx.db.execute(
        SOURCE,
        {
            "owner": ctx.owner,
            "project": ctx.agent.id,
            "version": q.configuration_version,
            "revision": ctx.revision,
            "profile": q.profile_revision,
            "build": q.build,
            "start": q.start,
            "end": q.end,
        },
    ).fetchall()
    if len(rows) > 10000:
        raise Conflict
    return rows


def quality(ctx, q):
    """Historical check operations in the window, not current draft coverage."""
    return ctx.db.execute(
        """SELECT count(*) AS checks,
            coalesce(sum(jsonb_array_length(receipt->'findings')),0)::bigint AS findings,
            count(*) FILTER (WHERE jsonb_array_length(receipt->'gaps')>0) AS incomplete
        FROM ai_req_quality_operations
        WHERE owner_id=%s AND project=%s AND receipt ? 'checks'
          AND (receipt->>'profile_revision')::int=%s
          AND created_at>=%s::date AND created_at<%s::date""",
        (ctx.owner, ctx.agent.id, q.profile_revision, q.start, q.end),
    ).fetchone()
