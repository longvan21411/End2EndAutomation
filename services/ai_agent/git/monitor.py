"""Projections of existing owner-scoped events, ledger calls and assigned snapshots."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ..rag import embeddings, ingest
from . import connections, evaluation, indexing, parser, policy, synchronization
from .providers import Unavailable


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid")
    view: Literal["overview", "status", "documents", "explorer"]
    project: str = ""
    offset: int = Field(default=0, ge=0, le=100000)


def totals(db, owner, agent):
    # Collapse retries before joining anything else. Token rows are independent calls.
    stats = db.execute(
        """WITH executions AS (
       SELECT w.workflow_id,w.status,s.playground,w.created_at,w.updated_at,
       count(*) FILTER(WHERE role='git') attempts,
       (array_agg(outcome ORDER BY e.sequence DESC) FILTER(WHERE role='git'))[1] last_result,
       (array_agg(outcome ORDER BY e.sequence DESC) FILTER(WHERE e.step='review'))[1] review,
       sum((agent_io->'output'->>'provider_calls')::int) calls
       FROM ai_workflows w JOIN ai_sessions s USING(owner_id,session_id)
       JOIN ai_workflow_events e USING(workflow_id)
       WHERE w.owner_id=%s AND s.agent_id=%s AND w.created_at>=now()-interval '30 days'
       AND (role='git' OR e.step='review') GROUP BY w.workflow_id,s.playground
       HAVING bool_or(role='git')
    ), terminal AS (
       SELECT *,status='completed' AND last_result='ok'
       AND review IS DISTINCT FROM 'partial' success FROM executions
       WHERE status IN ('completed','failed','rejected') AND NOT playground
    )
    SELECT count(*) executions, count(*) FILTER(WHERE NOT success) failed,
    round(100*avg(success::int),1)::float success_rate,
    round(avg(extract(epoch FROM updated_at-created_at)*1000),1)::float mean_ms,
    (SELECT sum(attempts)::bigint FROM executions WHERE NOT playground) attempts,
    (SELECT sum(calls)::bigint FROM executions WHERE NOT playground) provider_calls,
    (SELECT count(*) FROM executions WHERE playground) playground,
    (SELECT sum(total_tokens)::bigint FROM ai_agent_token_usage JOIN executions USING(workflow_id)
      WHERE owner_id=%s AND agent_role='git' AND NOT playground
      AND usage_source IN ('local','provider')) tokens FROM terminal""",
        (owner, agent.id, owner),
    ).fetchone()
    run = db.execute(
        """SELECT run_id FROM ai_git_evaluation_runs WHERE owner_id=%s
        AND project=%s AND configuration=%s AND suite=%s ORDER BY created_at DESC LIMIT 1""",
        (owner, agent.id, agent.configuration_version, evaluation.VERSION),
    ).fetchone()
    if run:
        rows = db.execute(
            "SELECT case_id,category,expected,observed FROM ai_git_evaluations WHERE run_id=%s",
            (run["run_id"],),
        ).fetchall()
        score = evaluation.metrics(rows)
        if score["complete"]:
            stats["accuracy"] = round(100 * (1 - len(score["failures"]) / score["total"]), 1)
    return stats


def vectors(db, options, p, job, adapter):
    if adapter.resolve(job["ref"]) != job["sha"]:
        raise Unavailable
    rows = db.execute(
        """SELECT path,vector_id,ordinal,line_start,line_end,language FROM ai_git_chunks
        JOIN ai_git_files USING(file_id) WHERE job_id=%s ORDER BY path,ordinal LIMIT 20""",
        (job["job_id"],),
    ).fetchall()
    if not rows:
        return []
    if any(not policy.permits(p, r["path"]) for r in rows):
        raise Unavailable
    store = embeddings.Chroma(options, "git_source_code")
    data = store.post(
        store.collection() + "/get",
        ids=[r["vector_id"] for r in rows],
        where={"revision_key": str(job["job_id"])},
        include=["metadatas"],
    )
    keys = {
        vid: meta.get("revision_key")
        for vid, meta in zip(data["ids"], data["metadatas"], strict=True)
    }
    if (
        adapter.resolve(job["ref"]) != job["sha"]
        or not db.execute(
            "SELECT 1 FROM ai_git_index_jobs WHERE job_id=%s AND state='ready'", (job["job_id"],)
        ).fetchone()
    ):
        raise Unavailable
    return [{**r, "revision_key": keys.get(r["vector_id"])} for r in rows]


def report(db, owner, subject, profiles, q, options):
    repos = []
    for agent in profiles:
        for item in connections.assigned(db, agent.id, subject):
            grants = set(item["grants"]) & set(agent.skills["git"])
            if grants:
                repos.append((agent, item, indexing.SKILL in grants))
    result = {"connected": len(repos), "items": []}
    scope = [UUID(item["repository_id"]) for _, item, visible in repos if visible]
    if q.view == "overview":
        result.update(totals(db, owner, profiles[0]))
        if scope:
            result.update(
                db.execute(
                    """SELECT sum((counts->>'files')::int) files,
              sum((counts->>'chunks')::int) chunks,
              (SELECT max(finished_at) FROM ai_git_sync_jobs s
                JOIN ai_git_repositories USING(repository_id,revision)
                WHERE repository_id=ANY(%s) AND state='completed') last_sync,
              (SELECT sum(total_tokens)::bigint FROM ai_agent_token_usage u JOIN ai_git_index_jobs i
               ON i.job_id=u.git_job_id JOIN ai_git_repositories r ON
               (i.repository_id,i.revision)=(r.repository_id,r.revision)
               WHERE u.owner_id=%s AND i.repository_id=ANY(%s)
               AND u.created_at>=now()-interval '30 days') indexing_tokens
              FROM ai_git_index_jobs JOIN ai_git_repositories USING(repository_id,revision)
              WHERE repository_id=ANY(%s) AND state='ready' AND parser=%s AND embedding=%s""",
                    (scope, owner, scope, scope, parser.VERSION, indexing.EMBEDDING),
                ).fetchone()
            )
        return result
    if q.view != "status":
        repos = [r for r in repos if r[2]]
    for agent, item, visible in repos[q.offset : q.offset + 4]:
        assigned = next(
            connections.assigned(db, agent.id, subject, identifier=UUID(item["repository_id"])),
            None,
        )
        if not assigned:
            continue
        p, adapter, _ = assigned
        row = {"project": agent.id, "name": p.name, "provider": p.provider, "branch": p.branch}
        if q.view == "status":
            if visible:
                health = synchronization.status(db, p, adapter, p.branch)
                row.update(
                    freshness=health["freshness"],
                    sync=health["last"],
                    last_success=health["last_success"],
                    schedule=health["schedule"],
                )
            else:
                try:
                    adapter.resolve(p.branch)
                    row["freshness"] = "reachable"
                except Unavailable:
                    row["freshness"] = "unavailable"
        else:
            jobs = indexing.status(db, p)
            row["jobs"] = jobs
            if q.view == "explorer":
                job = next(
                    (
                        j
                        for j in jobs
                        if j["state"] == "ready"
                        and j["parser"] == parser.VERSION
                        and j["embedding"] == indexing.EMBEDDING
                    ),
                    None,
                )
                if job:
                    try:
                        row["vectors"] = vectors(db, options, p, job, adapter)
                        row["sample_job"] = job["job_id"]
                    except (Unavailable, ingest.Unavailable):
                        row["warning"] = "Vector metadata unavailable or stale."
        latest = next(connections.assigned(db, agent.id, subject, identifier=p.repository_id), None)
        if latest and latest[0] == p:
            result["items"].append(row)
    result["more"] = len(repos) > q.offset + 4
    return result
