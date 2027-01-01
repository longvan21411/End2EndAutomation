"""Owner-scoped projections of the ledger, published knowledge and isolated jobs."""

from typing import Literal
from uuid import UUID

from pydantic import Field

from ..git.providers import Unavailable
from ..git.snapshots import Snapshot
from ..runner import browser
from ..storage import documents, git_sources
from .web_profile import ProfileRequest


class Query(browser.Strict):
    view: Literal[
        "Code Analysis",
        "Knowledge",
        "Execution History",
        "Token Usage",
        "Browser Debugging",
        "Test Execution",
    ]
    offset: int = Field(default=0, ge=0, le=1000000)
    days: int = Field(default=30, ge=1, le=3650)
    search: str = Field(default="", max_length=100)
    repo: UUID | None = None
    ref: str = Field(default="", max_length=240)


def read(db, owner, subject, agent, config, q, repo_access):
    if not agent or not agent.skills.get("react_express"):
        raise Unavailable
    meta = {}
    if q.view == "Knowledge":
        if not agent.can("react_express", "web_review"):
            raise Unavailable
        sql = f"""SELECT d.*,o.publisher,o.version,o.url,o.section,o.retrieved_at,o.retired_at,
          CASE WHEN o.retired_at IS NOT NULL THEN 'retired'
               WHEN o.publisher IS NOT NULL THEN 'approved' ELSE 'project' END review
          FROM (SELECT {documents.FIELDS} FROM ai_documents WHERE {documents.ACCESS}
          AND source NOT LIKE 'official/requirements/%%'
          AND scope=ANY(%s::text[]) AND (%s OR document_id=ANY(%s::uuid[]))) d
          LEFT JOIN ai_official_sources o USING(document_id,revision)
          """
        args = (
            owner,
            repo_access and agent.can("research", "repository"),
            *git_sources.scope(agent),
        )
        order = "updated_at DESC,document_id"
    elif q.view in ("Execution History", "Token Usage"):
        if q.view == "Token Usage":
            sql = """SELECT u.usage_id,u.workflow_id,u.event_id,u.created_at,u.provider,u.model,
              u.input_tokens,u.output_tokens,u.total_tokens,u.status,u.attempt,u.duration_ms,
              u.usage_source,'web_review' skill FROM ai_agent_token_usage u
              JOIN ai_workflows w USING(workflow_id,owner_id)
              JOIN ai_sessions s USING(session_id,owner_id)
              WHERE u.owner_id=%s AND s.agent_id=%s AND u.agent_role='react_express'
              AND u.usage_source IN ('provider','local')
              AND u.created_at>=now()-make_interval(days=>%s)"""
            order = "created_at DESC,usage_id"
        else:
            sql = """SELECT e.event_id,e.workflow_id,e.created_at,e.outcome,e.duration_ms,e.step,
              w.status,w.session_id,'web_review' skill FROM ai_workflow_events e
              JOIN ai_workflows w USING(workflow_id) JOIN ai_sessions s USING(session_id,owner_id)
              WHERE w.owner_id=%s AND s.agent_id=%s AND e.role='react_express'
              AND e.created_at>=now()-make_interval(days=>%s)"""
            order = "created_at DESC,event_id"
        args = (owner, agent.id, q.days)
    else:
        if not q.repo:
            raise Unavailable
        request = ProfileRequest(repo=q.repo, ref=q.ref)
        snap = Snapshot(db, owner, subject, agent, request, config)
        if q.view == "Code Analysis":
            snap.check()
            return {"revision": snap.sha, "ref": snap.ref}
        grants = []
        checks = (
            {"browser_debug": ["api_contract_review"]}
            if q.view == "Browser Debugging"
            else {
                "test_execution": ["test_generation"],
                "patch_verification": ["test_generation", "test_execution", "patch_generation"],
            }
        )
        for skill, needed in checks.items():
            if all(agent.can("react_express", k) for k in [skill, *needed]):
                grants.append(skill)
        if not grants:
            raise Unavailable
        meta = {"revision": snap.sha, "ref": snap.ref}
        sql = """SELECT run_id,skill,status,attempt,created_at,finished_at,expires_at,sha,
               artifact_digest FROM ai_agent_jobs WHERE owner_id=%s AND project=%s
               AND repository_id=%s AND ref=%s AND sha=%s AND scope_hash=%s
               AND configuration_version=%s AND expires_at>now() AND skill=ANY(%s)
               AND created_at>=now()-make_interval(days=>%s)"""
        args = (
            owner,
            agent.id,
            q.repo,
            snap.ref,
            snap.sha,
            snap.scope,
            agent.configuration_version,
            grants,
            q.days,
        )
        order = "created_at DESC,run_id"
    rows = db.execute(
        f"""WITH records AS ({sql}), selected AS (
        SELECT * FROM records r WHERE strpos(lower(row_to_json(r)::text),lower(%s))>0)
        SELECT count(*) OVER() total, * FROM selected ORDER BY {order} LIMIT 10 OFFSET %s""",
        (*args, q.search.strip(), q.offset),
    ).fetchall()
    if meta:
        snap.check()
    return {**meta, "items": rows, "total": rows[0]["total"] if rows else 0}
