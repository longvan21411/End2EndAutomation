"""Scoped, structured project lessons and transactional Git refresh projections."""

from typing import Literal
from uuid import UUID

from psycopg.types.json import Jsonb
from pydantic import Field

from ..git import browse, lessons, parser
from ..git.policy import permits
from ..git.providers import Unavailable
from ..git.snapshots import READS, Snapshot
from ..runner import proposals, suites
from ..runner.browser import Strict
from ..storage.chat import Conflict
from . import web_graph, web_profile


class Candidate(Strict):
    run_id: UUID
    consent: Literal[True]
    days: int = Field(default=30, ge=1, le=90, strict=True)


def refresh(db, owner, subject, agent, config, rid, ref, sha):
    if not READS <= set(agent.skills.get("git", ())):
        return
    builders = {}
    if agent.can("react_express", "web_review"):
        builders[web_profile.ANALYZER] = web_profile.build
    if agent.can("react_express", "dependency_analysis"):
        builders[f"react_express/dependency_analysis/v1/{parser.VERSION}"] = lambda snap: (
            web_graph.build(snap, "dependency_analysis")
        )
    if not builders:
        return
    request = web_profile.ProfileRequest(repo=rid, ref=ref, revision=sha)
    snap = Snapshot(db, owner, subject, agent, request, config)
    for analyzer, build in builders.items():
        if not snap.cached(analyzer):
            report = build(snap)
            if "unreadable_or_invalid" in report["limitations"]:
                raise Unavailable
            snap.store(analyzer, report)
    snap.check()
    db.execute(
        """DELETE FROM ai_agent_project_profiles WHERE repository_id=%s
        AND ref=%s AND sha<>%s""",
        (rid, ref, sha),
    )


def snapshot(db, owner, subject, agent, config, rid, ref):
    if not agent.can("react_express", "web_review"):
        raise Unavailable
    return Snapshot(
        db, owner, subject, agent, web_profile.ProfileRequest(repo=rid, ref=ref), config
    )


def propose(db, owner, subject, agent, config, q):
    row = db.execute(
        """SELECT * FROM ai_agent_jobs WHERE run_id=%s AND owner_id=%s
       AND project=%s AND skill='patch_verification' AND status='passed' AND expires_at>now()""",
        (q.run_id, owner, agent.id),
    ).fetchone()
    if not row:
        raise Unavailable
    _, report = suites.recheck(db, row, subject, agent, config)
    artifact = row["artifact"]
    proposal = report["proposal"]
    if (
        artifact.get("proposal") != proposal
        or proposals.verdict(artifact["before"], artifact["after"])[0] != "passed"
    ):
        raise Unavailable
    snap = snapshot(db, owner, subject, agent, config, row["repository_id"], row["ref"])
    if snap.sha != row["sha"] or snap.scope != row["scope_hash"]:
        raise browse.Stale
    evidence = {
        "symptom": "Missing reply breaks rendering",
        "cause": proposal["finding"],
        "resolution": proposal["rationale"],
        "risk": proposal["risk"],
        "profile": report["command_profile"],
        "proposal_digest": proposal["proposal_digest"],
        "test_digest": report["test_digest"],
        "regression_run": proposal["regression_run"],
        "before": artifact["before"]["results"],
        "after": artifact["after"]["results"],
    }
    if not all(lessons.checks(evidence["resolution"]).values()):
        raise Unavailable
    snap.check()
    return db.execute(
        """INSERT INTO ai_web_lessons(project,repository_id,ref,sha,scope_hash,path,
        evidence,run_id,author,expires_at,supersedes)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,now()+make_interval(days=>%s),
        (SELECT lesson_id FROM ai_web_lessons WHERE repository_id=%s AND ref=%s
        AND path=%s AND state='published'))
        RETURNING lesson_id,state,expires_at""",
        (
            agent.id,
            snap.rid,
            snap.ref,
            snap.sha,
            snap.scope,
            report["path"],
            Jsonb(evidence),
            q.run_id,
            owner,
            q.days,
            snap.rid,
            snap.ref,
            report["path"],
        ),
    ).fetchone()


def listing(db, owner, subject, agent, config, rid, ref, admin, approved, cursor, limit):
    snap = snapshot(db, owner, subject, agent, config, rid, ref)
    rows = db.execute(
        """SELECT lesson_id,state,sha,path,expires_at,submitted_at,run_id,supersedes,
      author=%s mine,expires_at>now() AND sha=%s fresh,evidence,
      (SELECT json_agg(json_build_object('action',action,'reason',reason,'at',occurred_at)
        ORDER BY occurred_at) FROM ai_web_lesson_events e WHERE e.lesson_id=l.lesson_id) events
      FROM ai_web_lessons l WHERE project=%s AND repository_id=%s AND ref=%s AND scope_hash=%s
      AND (%s::uuid IS NULL OR lesson_id<%s)
      AND ((state='published' AND expires_at>now() AND sha=%s) OR (NOT %s AND (%s OR author=%s)))
      ORDER BY lesson_id DESC LIMIT %s""",
        (
            owner,
            snap.sha,
            agent.id,
            rid,
            ref,
            snap.scope,
            cursor,
            cursor,
            snap.sha,
            approved,
            admin,
            owner,
            limit,
        ),
    ).fetchall()
    for row in rows:
        if not permits(snap.policy, row["path"]):
            raise Unavailable
        row["can_review"] = admin and not row["mine"]
        if not row["fresh"]:
            row.pop("evidence")
    snap.check()
    return rows


def decide(db, owner, subject, agent, config, lid, q):
    with db.transaction():
        row = db.execute(
            """SELECT *,expires_at>now() valid FROM ai_web_lessons
          WHERE lesson_id=%s AND project=%s FOR UPDATE""",
            (lid, agent.id),
        ).fetchone()
        if not row or owner == row["author"]:
            raise Unavailable
        snap = snapshot(db, owner, subject, agent, config, row["repository_id"], row["ref"])
        if snap.scope != row["scope_hash"] or not permits(snap.policy, row["path"]):
            raise Unavailable
        expected = {"withdraw": "published", "rollback": "superseded"}.get(q.action, "pending")
        if row["state"] != expected:
            raise Conflict
        state = {"withdraw": "withdrawn", "reject": "rejected"}.get(q.action, "published")
        if state == "published":
            if not row["valid"] or row["sha"] != snap.sha:
                raise browse.Stale
            current = db.execute(
                """SELECT lesson_id,supersedes FROM ai_web_lessons
               WHERE repository_id=%s AND ref=%s
        AND path=%s AND state='published' FOR UPDATE""",
                (snap.rid, snap.ref, row["path"]),
            ).fetchone()
            if q.action == "rollback":
                if not current or current["supersedes"] != lid:
                    raise Conflict
            elif (current and current["lesson_id"]) != row["supersedes"]:
                raise Conflict
            if current:
                db.execute(
                    "UPDATE ai_web_lessons SET state='superseded' WHERE lesson_id=%s",
                    (current["lesson_id"],),
                )
        snap.check()
        db.execute("UPDATE ai_web_lessons SET state=%s WHERE lesson_id=%s", (state, lid))
        db.execute(
            """INSERT INTO ai_web_lesson_events(lesson_id,actor,action,reason)
        VALUES (%s,%s,%s,%s)""",
            (lid, owner, q.action, q.reason),
        )
        return {"state": state}
