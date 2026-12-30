"""Report persisted, redacted React/Node.js observations without duplicating the ledger."""

from time import monotonic
from typing import Literal
from uuid import UUID

from pydantic import Field

from ..git import connections, parser
from ..git.providers import Unavailable
from ..git.snapshots import READS
from ..runner.browser import Strict
from . import web_dashboard


class Query(Strict):
    view: Literal["activity", "trace", "logs", "tokens", "status", "documents", "explorer"]
    project: str = Field(default="", max_length=48)
    workflow_id: UUID | None = None
    levels: list[Literal["Information", "Debug", "Error", "Unknown"]] = Field(
        default_factory=lambda: ["Information", "Debug", "Error", "Unknown"], max_length=4
    )
    offset: int = Field(default=0, ge=0, le=100000)


def link(db, owner, agent, value):
    if value is None:
        return None
    try:
        wid = UUID(value)
    except ValueError:
        raise Unavailable from None
    if (
        not agent.can("react_express", "web_review")
        or not db.execute(
            """SELECT 1 FROM ai_workflows w
        JOIN ai_sessions s USING(session_id,owner_id) JOIN ai_workflow_events e USING(workflow_id)
        WHERE owner_id=%s AND workflow_id=%s AND s.agent_id=%s AND e.role='react_express'""",
            (owner, wid, agent.id),
        ).fetchone()
    ):
        raise Unavailable
    return wid


def record(db, owner, request_id, agent, skill, payload, wid, start, response):
    data, code = response if isinstance(response, tuple) else (response, 200)
    if code >= 400 or not isinstance(data, dict):
        return
    findings = data.get("findings")
    outcome = "partial" if data.get("partial") else "queued" if data.get("run_id") else "ok"
    db.execute(
        """INSERT INTO ai_web_operations(request_id,owner_id,project,repository_id,
      policy_revision,configuration_version,ref,sha,skill,outcome,duration_ms,findings,run_id,workflow_id)
      SELECT %s,%s,project,repository_id,revision,%s,
       coalesce(nullif(%s,''),branch),%s,%s,%s,%s,%s,%s,%s
      FROM ai_git_repositories WHERE project=%s AND repository_id=%s
      ON CONFLICT(request_id) DO NOTHING""",
        (
            request_id,
            owner,
            agent.configuration_version,
            payload.ref,
            data.get("revision") or data.get("sha"),
            skill,
            outcome,
            round(1000 * (monotonic() - start)),
            len(findings) if findings is not None else None,
            data.get("run_id"),
            wid,
            agent.id,
            payload.repo,
        ),
    )


def usage(db, owner, project, wid):
    # Each usage_id belongs to at most one workflow. Do not join to events or jobs.
    return db.execute(
        """SELECT u.provider,count(*) calls,count(*) FILTER(WHERE u.total_tokens IS NULL) missing,
      sum(u.input_tokens)::bigint inputs,sum(u.output_tokens)::bigint outputs,
      sum(u.total_tokens)::bigint tokens,
      count(*) FILTER(WHERE u.status='error') errors
      FROM ai_agent_token_usage u JOIN ai_workflows w USING(workflow_id,owner_id)
      JOIN ai_sessions s USING(session_id,owner_id)
      WHERE u.owner_id=%s AND s.agent_id=%s AND u.agent_role='react_express'
        AND u.usage_source IN ('provider','local') AND (%s::uuid IS NULL OR w.workflow_id=%s)
        GROUP BY u.provider ORDER BY u.provider""",
        (owner, project, wid, wid),
    ).fetchall()


def attempts(db, owner, project, wid):
    return db.execute(
        """SELECT e.created_at,e.event_id,e.workflow_id,w.session_id,
        w.sequence prompt_sequence,w.status workflow_status,e.outcome,e.duration_ms,
        'react_express' role,'web_review' skill,
        e.agent_io->'input'->>'history_messages' history_messages,
        e.agent_io->'output'->>'answer_characters' answer_characters,
        e.agent_io->'output'->>'citations' citations,
        e.agent_io->'output'->>'result' result,
        e.agent_io->'output'->>'attempt' attempt,
        (SELECT outcome FROM ai_workflow_events r WHERE r.workflow_id=e.workflow_id
           AND r.role='reviewer' ORDER BY sequence DESC LIMIT 1) review,
        a.decision,a.action_id,
        (SELECT request_id FROM ai_agent_token_usage u WHERE u.event_id=e.event_id
          AND u.owner_id=w.owner_id ORDER BY u.created_at LIMIT 1) request_id
      FROM ai_workflow_events e JOIN ai_workflows w USING(workflow_id)
      JOIN ai_sessions s USING(session_id,owner_id)
      LEFT JOIN ai_actions a USING(workflow_id,owner_id)
      WHERE w.owner_id=%s AND s.agent_id=%s AND e.role='react_express'
        AND (%s::uuid IS NULL OR e.workflow_id=%s)
      ORDER BY e.created_at DESC LIMIT 200""",
        (owner, project, wid, wid),
    ).fetchall()


def operations(db, owner, subject, agent, wid):
    access = {}
    for repo in connections.assigned(db, agent.id, subject):
        if READS <= set(repo["grants"]) & set(repo["operations"]) & set(
            agent.skills.get("git", [])
        ):
            access[UUID(repo["repository_id"])] = repo
    if not access:
        return []
    rows = db.execute(
        """SELECT o.created_at,o.request_id,o.skill,o.workflow_id,o.repository_id,
        o.ref,o.sha,o.policy_revision,o.findings,o.run_id,o.duration_ms,
        CASE WHEN o.run_id IS NULL THEN o.outcome ELSE coalesce(j.status,'expired') END outcome,
        j.attempt,j.finished_at,j.cleanup_pending,
        j.artifact->'run'->>'elapsed_ms' compute_ms,j.artifact->'before'->>'elapsed_ms' before_ms,
        j.artifact->'after'->>'elapsed_ms' after_ms,j.artifact->>'reason' verification,
        j.artifact->>'failure' failure,
        (SELECT l.state FROM ai_web_lessons l WHERE l.run_id=o.run_id AND l.author=o.owner_id
          AND l.expires_at>now()) lesson
      FROM ai_web_operations o
      LEFT JOIN ai_agent_jobs j ON j.run_id=o.run_id AND j.owner_id=o.owner_id
      WHERE o.owner_id=%s AND o.project=%s AND o.configuration_version=%s
        AND (%s::uuid IS NULL OR o.workflow_id=%s)
        AND o.repository_id=ANY(%s::uuid[]) ORDER BY o.created_at DESC LIMIT 200""",
        (owner, agent.id, agent.configuration_version, wid, wid, list(access)),
    ).fetchall()
    return [
        dict(r, role="react_express")
        for r in rows
        if r["ref"] in access[r["repository_id"]]["refs"]
        and r["policy_revision"] == access[r["repository_id"]]["revision"]
        and agent.can("react_express", "web_review" if r["skill"] == "profile" else r["skill"])
    ]


def level(row):
    match row["outcome"]:
        case "error" | "failed" | "blocked" | "timed_out":
            return "Error"
        case "ok":
            return "Debug"
        case "partial" | "queued" | "running" | "passed" | "cancelled" | "reject":
            return "Information"
        case _:
            return "Unknown"


def report(db, owner, subject, profiles, config, q, repo_access):
    allowed = {key: a for key, a in profiles.items() if a.skills.get("react_express")}
    project = q.project or next(iter(allowed), "")
    if not q.project and q.workflow_id:
        # The trace feed can change focus to a workflow using another specialist.
        linked = db.execute(
            """SELECT agent_id FROM ai_workflows w
          JOIN ai_sessions s USING(session_id,owner_id)
          WHERE w.owner_id=%s AND w.workflow_id=%s""",
            (owner, q.workflow_id),
        ).fetchone()
        if linked and linked["agent_id"] in allowed:
            project = linked["agent_id"]
    if project not in allowed:
        raise Unavailable
    agent = allowed[project]
    stamp = db.execute("SELECT now() checked_at").fetchone()
    result = {**stamp, "project": project, "projects": list(allowed), "items": []}
    if q.view == "documents":
        return {
            **result,
            **web_dashboard.read(
                db,
                owner,
                subject,
                agent,
                config,
                web_dashboard.Query(view="Knowledge", offset=q.offset),
                repo_access,
            ),
        }
    rows = operations(db, owner, subject, agent, q.workflow_id)
    if q.view == "status":
        parsed, _ = parser.parse("check.ts", b"export const value: number = 1;")
        result["parser"] = (
            parser.VERSION if parsed and parsed["mode"] == "syntax" else "unavailable"
        )
        result["workers"] = db.execute(
            """SELECT skill,checked_at,checked_at>now()-interval '5 minutes' recent
         FROM ai_worker_polls WHERE skill=ANY(%s) ORDER BY skill""",
            (agent.skills["react_express"],),
        ).fetchall()
        result["queue"] = db.execute(
            """SELECT skill,status,count(*) jobs,
         count(*) FILTER(WHERE cleanup_pending) cleanup_pending,
         count(*) FILTER(WHERE lease_until<now() OR (status='queued' AND deadline<now())) overdue
         FROM ai_agent_jobs WHERE owner_id=%s AND project=%s AND configuration_version=%s
         AND skill=ANY(%s) AND (status IN ('queued','running') OR cleanup_pending)
         GROUP BY skill,status""",
            (owner, project, agent.configuration_version, agent.skills["react_express"]),
        ).fetchall()
    if q.view == "tokens":
        result["usage"] = usage(db, owner, project, q.workflow_id)
    if q.view in ("trace", "activity", "logs", "explorer", "tokens") and agent.can(
        "react_express", "web_review"
    ):
        rows.extend(attempts(db, owner, project, q.workflow_id))
    for row in rows:
        row["level"] = level(row)
    rows = sorted(
        (r for r in rows if r["level"] in q.levels), key=lambda r: r["created_at"], reverse=True
    )
    result.update(total=len(rows), items=rows[q.offset : q.offset + 20])
    return result
