"""Read-only personal Requirement metrics. No cached grants or copied ledger entries."""

from . import requirement_specifications

SKILLS = ("requirement_report",)
ACCESS = (*SKILLS, *requirement_specifications.ACCESS)


def usage(rows):
    rows = [r for r in rows if r["agent_role"] == "requirement"]
    calls = sum(r["calls"] for r in rows)
    missing = sum(r["missing"] for r in rows)
    measured = [r["total"] for r in rows if r["total"] is not None]
    return {
        "state": "no_data" if not rows else "partial" if missing else "measured",
        "calls": calls,
        "missing": missing,
        "known_tokens": sum(measured) if measured else None,
        "cost": None,
        "providers": rows,
    }


def compute(db, scope, revision):
    from ..storage.token_report import agent_usage

    args = (*scope, revision)
    summary = db.execute(
        """WITH current AS (
        SELECT * FROM ai_req_quality_peers WHERE owner_id=%s AND project=%s AND profile_revision=%s
        ), checked AS (
        SELECT DISTINCT requirement_id,revision FROM current JOIN ai_req_quality_operations
        USING(owner_id,project,requirement_id,revision) WHERE receipt ? 'checks'
        ), issues AS (
        SELECT f.* FROM current JOIN ai_req_current_findings f
        USING(owner_id,project,requirement_id,revision) WHERE state <> 'dismissed'
        )
        SELECT statement_timestamp() AS generated_at,
        (SELECT count(*) FROM current) AS drafts,
        (SELECT count(*) FROM checked) AS checked,
        (SELECT count(*) FROM issues WHERE severity='blocking') AS blockers,
        (SELECT count(*) FROM issues) AS open_findings,
        (SELECT count(*) FROM ai_req_sources WHERE owner_id=%s AND project=%s
         AND coalesce(profile_revision,0)=%s) AS document_revisions""",
        (*args, *args),
    ).fetchone()
    trend = db.execute(
        """SELECT created_at,receipt->>'request_id' AS request_id,
        jsonb_array_length(receipt->'findings') AS findings,receipt->'gaps' AS gaps
        FROM ai_req_quality_operations WHERE owner_id=%s AND project=%s
        AND (receipt->>'profile_revision')::int=%s AND receipt ? 'checks'
        ORDER BY created_at DESC, operation_key LIMIT 20""",
        args,
    ).fetchall()
    baselines = db.execute(
        """WITH latest AS (SELECT record_id,created_at FROM ai_req_records
        WHERE owner_id=%s AND project=%s AND (receipt->>'profile_revision')::int=%s
        AND kind='baselines' ORDER BY created_at DESC,record_id LIMIT 2)
        SELECT record_id::text,created_at,count(*) AS members,
        count(p.requirement_id) AS current_members
        FROM latest JOIN ai_req_record_members m USING(record_id)
        LEFT JOIN ai_req_quality_peers p USING(requirement_id,revision)
        GROUP BY record_id,created_at ORDER BY created_at DESC,record_id LIMIT 2""",
        args,
    ).fetchall()
    activity = db.execute(
        """SELECT u.created_at,u.usage_id,u.workflow_id,u.event_id,u.request_id,
        w.status AS workflow_status,u.status,u.duration_ms,u.usage_source,u.total_tokens
        FROM ai_agent_token_usage u JOIN ai_workflows w USING(owner_id,workflow_id)
        JOIN ai_sessions s USING(owner_id,session_id)
        WHERE u.owner_id=%s AND s.agent_id=%s AND NOT s.playground
        AND u.agent_role='requirement' ORDER BY u.created_at DESC,u.usage_id LIMIT 20""",
        scope,
    ).fetchall()
    total = summary["drafts"]
    return {
        "definition": "requirement-report-v1",
        "scope": {"project": scope[1], "account": "self", "profile_revision": revision},
        "filters": {
            "drafts": "current",
            "usage": "all project Requirement workflows excluding playground",
            "recent_checks": 20,
            "latest_baselines": 2,
        },
        **summary,
        "coverage": summary["checked"] / total if total else None,
        "quality_state": "no_data"
        if not total
        else "partial"
        if summary["checked"] < total or any(t["gaps"] for t in trend)
        else "measured",
        "activity": activity,
        "trend": trend,
        "baselines": baselines,
        "member_delta": baselines[0]["members"] - baselines[1]["members"]
        if len(baselines) == 2
        else None,
        "usage": usage(agent_usage(db, *scope)),
    }
