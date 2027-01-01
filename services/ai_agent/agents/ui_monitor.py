"""Scope UI evidence before projecting summaries. Count original ledger rows exactly once."""

from collections import Counter
from typing import Annotated

from pydantic import Field, TypeAdapter

from ..git import browse
from ..git.providers import Unavailable
from ..rag import design, retrieve
from ..runner import broker, inspection
from .web_monitor import level

Rate = Annotated[float, Field(strict=True, ge=0, le=1e6, allow_inf_nan=False)]


def workflow(db, owner, wid):
    return db.execute(
        """SELECT w.workflow_id,w.session_id,w.sequence AS prompt_sequence,
        m.message_id,s.agent_id,w.status workflow_status
        FROM ai_workflows w JOIN ai_sessions s USING(session_id,owner_id)
        JOIN ai_messages m USING(session_id,owner_id,sequence)
        WHERE w.owner_id=%s AND w.workflow_id=%s AND EXISTS
        (SELECT FROM ai_workflow_events e WHERE e.workflow_id=w.workflow_id AND e.role='ui_ux')""",
        (owner, wid),
    ).fetchone()


def steps(db, owner, project, wid):
    return db.execute(
        """SELECT e.created_at,e.event_id,e.workflow_id,w.session_id,
        m.message_id,w.sequence prompt_sequence,w.status workflow_status,e.outcome,e.duration_ms,
        e.role,e.step,'ui_review' skill,
        (SELECT jsonb_agg(jsonb_build_object('event_id',x.event_id,'step',x.step,
         'role',x.role,'outcome',x.outcome,'duration_ms',x.duration_ms) ORDER BY x.sequence)
         FROM ai_workflow_events x WHERE x.workflow_id=w.workflow_id) workflow_steps,
        (SELECT jsonb_agg(u.usage_id) FROM ai_agent_token_usage u WHERE u.event_id=e.event_id
         AND u.owner_id=w.owner_id AND u.usage_source IN ('provider','local')) call_ids,
        e.agent_io->'input'->>'history_messages' history_messages,
        e.agent_io->'output'->>'answer_characters' answer_characters,
        e.agent_io->'output'->>'citations' citations,
        e.agent_io->'output'->>'attempt' attempt,
        (SELECT request_id FROM ai_agent_token_usage u WHERE u.event_id=e.event_id
         AND u.owner_id=w.owner_id ORDER BY u.created_at LIMIT 1) request_id
        FROM ai_workflow_events e JOIN ai_workflows w USING(workflow_id)
        JOIN ai_sessions s USING(session_id,owner_id)
        JOIN ai_messages m ON m.session_id=w.session_id AND m.sequence=w.sequence
        WHERE w.owner_id=%s AND s.agent_id=%s AND e.role='ui_ux'
        AND (%s::uuid IS NULL OR e.workflow_id=%s) ORDER BY e.created_at DESC LIMIT 200""",
        (owner, project, wid, wid),
    ).fetchall()


def jobs(db, owner, subject, agent, config, wid):
    rows = db.execute(
        """SELECT j.*,t.status_code,t.duration_ms http_ms,
        extract(epoch FROM coalesce(j.started_at,j.finished_at,now())-j.created_at)::int queue_s,
        extract(epoch FROM j.finished_at-j.started_at)*1000 elapsed
        FROM ai_agent_jobs j LEFT JOIN ai_request_traces t ON
        t.request_id=j.artifact->>'request_id' AND t.owner_id=j.owner_id
        WHERE j.owner_id=%s AND project=%s AND j.skill='ui_inspection'
        AND j.expires_at>now() AND (%s::uuid IS NULL OR j.ui_workflow_id=%s)
        ORDER BY j.created_at DESC LIMIT 200""",
        (owner, agent.id, wid, wid),
    ).fetchall()
    authorized = {}
    for row in rows:
        artifact = row["artifact"]
        if not artifact or broker.digest(artifact) != row["artifact_digest"]:
            continue
        key = (row["repository_id"], row["ref"], row["sha"], row["scenario_digest"])
        if key not in authorized:
            try:
                snap, _ = inspection.recheck(db, row, subject, agent, config)
                authorized[key] = snap.scope
            except (Unavailable, browse.Stale, TimeoutError):
                authorized[key] = None
        if row["scope_hash"] != authorized[key]:
            continue
        run = row["run_id"]
        item = {
            k: row[k]
            for k in (
                "run_id",
                "created_at",
                "finished_at",
                "expires_at",
                "attempt",
                "artifact_digest",
                "sha",
                "ref",
                "repository_id",
                "queue_s",
                "cleanup_pending",
                "http_ms",
                "status_code",
            )
        }
        if row["ui_workflow_id"]:
            linked = workflow(db, owner, row["ui_workflow_id"])
            if not linked or linked["agent_id"] != agent.id:
                continue
            item.update(linked)
        item.update(
            skill=artifact["scenario"],
            outcome=row["status"],
            request_id=artifact["request_id"],
            duration_ms=int(row["elapsed"]) if row["elapsed"] is not None else None,
            findings=sum(
                bool(f.get("fingerprint"))
                for f in artifact.get("findings", artifact.get("checks", []))
            ),
            coverage=artifact.get("coverage"),
            retries=max(0, row["attempt"] - 1),
        )
        item["decisions"] = db.execute(
            """SELECT p.proposal_id,p.version,p.digest,d.decision
          FROM ai_ui_design_proposals p LEFT JOIN ai_ui_design_decisions d USING(proposal_id)
          WHERE p.run_id=%s AND p.expires_at>now() AND
          ('ui_'||(p.specification->>'kind'))=ANY(%s) ORDER BY p.created_at DESC LIMIT 50""",
            (run, agent.skills["ui_ux"]),
        ).fetchall()
        item["reviews"] = db.execute(
            """SELECT finding,disposition,created_at
          FROM ai_ui_triage WHERE run_id=%s ORDER BY review_id DESC LIMIT 50""",
            (run,),
        ).fetchall()
        if agent.can("ui_ux", "ui_visual_regression"):
            item["baselines"] = db.execute(
                """SELECT b.version,b.decision,b.created_at
              FROM ai_ui_visual_baselines b JOIN ai_ui_screenshots s USING(handle)
              WHERE s.run_id=%s AND b.project=%s AND b.owner_id=%s""",
                (run, agent.id, owner),
            ).fetchall()
        item["vision_requests"] = [
            r["vision_request"]
            for r in db.execute(
                "SELECT vision_request FROM ai_ui_screenshots WHERE run_id=%s "
                "AND vision_request IS NOT NULL",
                (run,),
            ).fetchall()
        ]
        yield item


def ledger(db, owner, project, wid, requests):
    return db.execute(
        """SELECT u.provider,u.model,count(*) calls,count(*) FILTER
        (WHERE u.total_tokens IS NULL) missing,sum(u.total_tokens)::bigint tokens,
        sum(u.input_tokens)::bigint inputs,sum(u.output_tokens)::bigint outputs,
        count(*) FILTER(WHERE u.status='error') errors
        FROM ai_agent_token_usage u LEFT JOIN ai_workflows w USING(workflow_id,owner_id)
        LEFT JOIN ai_sessions s USING(session_id,owner_id)
        WHERE u.owner_id=%s AND u.agent_role='ui_ux' AND u.usage_source IN ('provider','local')
        AND ((s.agent_id=%s AND (%s::uuid IS NULL OR w.workflow_id=%s)) OR
          (u.workflow_id IS NULL AND u.request_id=ANY(%s) AND u.step='ui_screenshot_analysis'))
        GROUP BY u.provider,u.model""",
        (owner, project, wid, wid, requests),
    ).fetchall()


def estimate(config, usage):
    if not usage:
        return 0
    try:
        rates = TypeAdapter(dict[str, tuple[Rate, Rate]]).validate_json(
            config.get("AI_UI_MODEL_RATES", "{}")
        )
    except ValueError:
        return None
    cost = 0
    for row in usage:
        if (
            row["provider"] != "BMF"
            or row["model"] not in rates
            or row["missing"]
            or row["inputs"] is None
            or row["outputs"] is None
        ):
            return None
        incoming, outgoing = rates[row["model"]]
        cost += (incoming * row["inputs"] + outgoing * row["outputs"]) / 1_000_000
    return cost


def documents(db, owner, agent, version):
    if not design.permitted(agent):
        raise Unavailable
    rows = retrieve.design_rows(db, owner, agent, version)
    return db.execute(
        """SELECT d.document_id,d.revision,d.chunk_count,d.updated_at created_at,
        s.publisher source,s.version,s.retrieved_at,
        (SELECT sum(u.total_tokens)::bigint FROM ai_agent_token_usage u
         WHERE u.document_id=d.document_id AND u.revision=d.revision AND u.owner_id=%s
         AND u.provider='MiniLM' AND u.usage_source='local') embedding_tokens
        FROM ai_documents d JOIN ai_official_sources s USING(document_id,revision)
        WHERE d.document_id=ANY(%s::uuid[]) AND s.retired_at IS NULL
        ORDER BY d.updated_at DESC""",
        (owner, [r["document_id"] for r in rows if design.allowed(r, agent)]),
    ).fetchall(), rows


def report(db, owner, subject, profiles, config, q, version):
    allowed = {k: a for k, a in profiles.items() if a.can("ui_ux", "ui_review")}
    linked = workflow(db, owner, q.workflow_id) if q.workflow_id else None
    project = q.project or (linked["agent_id"] if linked else next(iter(allowed), ""))
    if project not in allowed or q.workflow_id and (not linked or linked["agent_id"] != project):
        raise Unavailable
    agent = allowed[project]
    result = dict(
        project=project, projects=list(allowed), **db.execute("SELECT now() checked_at").fetchone()
    )
    if q.view == "documents":
        rows, metadata = documents(db, owner, agent, version)
        lookup = {r["document_id"]: r for r in metadata}
        for row in rows:
            info = lookup[row["document_id"]]
            row["outcome"] = "ready" if info["indexed"] and design.fresh(info) else "stale"
        size = 10
    else:
        size = 20
        rows = list(jobs(db, owner, subject, agent, config, q.workflow_id))
        if q.view == "status":
            result["workers"] = db.execute("""SELECT skill,checked_at,
               checked_at>now()-interval '5 minutes' recent FROM ai_worker_polls
               WHERE skill='ui_inspection'""").fetchall()
            counts = Counter(r["outcome"] for r in rows if r["outcome"] in ("queued", "running"))
            result["pending"] = dict(counts)
        else:
            usage = ledger(
                db, owner, project, q.workflow_id, [v for r in rows for v in r["vision_requests"]]
            )
            result.update(usage=usage, cost_usd=estimate(config, usage))
            rows.extend(steps(db, owner, project, q.workflow_id))
    for row in rows:
        row["level"] = level(row)
    rows = sorted(
        (r for r in rows if r["level"] in q.levels), key=lambda r: r["created_at"], reverse=True
    )
    return dict(result, total=len(rows), items=rows[q.offset : q.offset + size])
