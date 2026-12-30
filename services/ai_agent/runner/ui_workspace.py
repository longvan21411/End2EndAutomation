"""Read one authorized deployment at a time. Never infer permission from cached job data."""

from typing import Literal
from uuid import UUID

from pydantic import Field

from ..agents import ui_profile, ui_system
from ..git import connections
from ..git.providers import Unavailable
from ..git.snapshots import READS
from ..rag import design
from . import browser, inspection, media, proposals_ui

SCENARIOS = ("inspect-v1", "journey-v1", "accessibility-v1", "responsive-v1", "capture-v1")


class Query(browser.Strict):
    repo: UUID | None = None
    ref: str = Field(default="", max_length=240)
    offset: int = Field(default=0, ge=0, le=100000)
    scenario: Literal[
        "", "inspect-v1", "journey-v1", "accessibility-v1", "responsive-v1", "capture-v1"
    ] = ""
    status: Literal[
        "", "queued", "running", "passed", "failed", "blocked", "timed_out", "cancelled"
    ] = ""


class Triage(browser.Strict):
    finding: media.Digest
    disposition: Literal["assigned", "confirmed", "retest", "resolved"]


def triage(db, owner, subject, agent, config, run, q):
    with db.transaction():
        report = inspection.control(db, owner, subject, agent, run, "artifact", config)
        proposals_ui.evidence(report["artifact"], [q.finding])
        return db.execute(
            """INSERT INTO ai_ui_triage(run_id,finding,disposition,reviewer)
          VALUES(%s,%s,%s,%s) RETURNING *""",
            (run, q.finding, q.disposition, subject),
        ).fetchone()


def workspace(db, owner, subject, agent, config, q, approver):
    if not agent.can("ui_ux", "ui_review"):
        raise Unavailable
    repositories = [
        {"repo": p["repository_id"], "name": p["name"], "ref": ref}
        for p in connections.assigned(db, agent.id, subject)
        if READS <= set(p["grants"]) & set(agent.skills.get("git", []))
        for ref in dict.fromkeys([p["branch"], *p["refs"]])
        if ref in p["refs"]
    ]
    skills = agent.skills["ui_ux"]
    result = {
        "repositories": repositories,
        "skills": skills,
        "approver": approver,
        "knowledge": design.permitted(agent),
        "systems": [s for s in ui_system.SKILLS if s in skills],
        "worker": db.execute("""SELECT checked_at,checked_at>now()-interval '5 minutes' recent
         FROM ai_worker_polls WHERE skill='ui_inspection'""").fetchone(),
        "scenarios": [],
        "items": [],
        "total": 0,
    }
    if not q.repo:
        return result
    req = ui_profile.Request(repo=q.repo, ref=q.ref)
    profile, _, snap = ui_profile.profile(db, owner, subject, agent, req, config)
    result["profile"] = profile
    req.revision = snap.sha
    try:
        target = inspection.authorized_target(subject, agent, req, config)
    except Unavailable:
        return result
    digests = []
    for scenario in SCENARIOS:
        try:
            _, digest = inspection.bind(profile, target, subject, agent, scenario, config)
        except Unavailable:
            continue
        result["scenarios"].append(scenario)
        if not q.scenario or scenario == q.scenario:
            digests.append(digest)
    rows = db.execute(
        """WITH scoped AS (SELECT * FROM ai_agent_jobs
        WHERE owner_id=%s AND project=%s AND repository_id=%s AND ref=%s AND sha=%s
        AND skill='ui_inspection' AND scope_hash=%s AND scenario_digest=ANY(%s)
        AND expires_at>now() AND (%s='' OR status=%s))
        SELECT page.*,totals.total FROM (SELECT count(*) total FROM scoped) totals
        LEFT JOIN (SELECT * FROM scoped ORDER BY created_at DESC,run_id
                   LIMIT 10 OFFSET %s) page ON true
        ORDER BY page.created_at DESC,page.run_id""",
        (
            owner,
            agent.id,
            snap.rid,
            snap.ref,
            snap.sha,
            snap.scope,
            digests,
            q.status,
            q.status,
            q.offset,
        ),
    ).fetchall()
    result["total"] = rows[0]["total"]
    for row in rows:
        if not row["run_id"]:
            continue
        result["items"].append(dict(browser.summary(row), scenario=row["artifact"]["scenario"]))
    snap.check()
    return result


def details(db, run, agent):
    return {
        "reviews": db.execute(
            """SELECT * FROM ai_ui_triage WHERE run_id=%s
        ORDER BY review_id DESC LIMIT 200""",
            (run,),
        ).fetchall(),
        "designs": db.execute(
            """SELECT p.proposal_id,p.digest,p.version,
        p.specification->>'kind' kind,d.decision,p.created_at FROM ai_ui_design_proposals p
        LEFT JOIN ai_ui_design_decisions d USING(proposal_id) WHERE p.run_id=%s
        AND p.expires_at>now() AND ('ui_'||(p.specification->>'kind'))=ANY(%s)
        ORDER BY p.created_at DESC LIMIT 50""",
            (run, agent.skills["ui_ux"]),
        ).fetchall(),
    }
