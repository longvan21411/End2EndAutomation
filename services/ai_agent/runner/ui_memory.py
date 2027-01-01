"""Consent-based lessons. PostgreSQL maintains the project index in the decision transaction."""

from typing import Literal
from uuid import UUID

from pydantic import Field, StrictBool, model_validator

from ..git.lessons import checks
from ..git.providers import Unavailable
from . import broker, browser, media
from . import proposals_ui as designs


class Request(browser.Strict):
    action: Literal["suggest", "approve", "reject", "withdraw", "delete", "history"]
    proposal_id: UUID
    digest: media.Digest
    lesson_id: UUID | None = None
    supersedes: UUID | None = None
    consent: StrictBool = False
    finding: media.Digest | None = None
    kind: Literal["rule", "preference", "exception"] | None = None
    guidance: str = Field(default="", max_length=300, pattern=r"^[^<>\x00-\x1f]*$")
    rationale: str = Field(default="", max_length=300, pattern=r"^[^<>\x00-\x1f]*$")
    hours: int = Field(default=24, ge=1, le=720, strict=True)

    @model_validator(mode="after")
    def validate_request(self):
        if self.action == "suggest":
            if not (
                self.consent
                and self.finding
                and self.kind
                and all(all(checks(x.strip()).values()) for x in (self.guidance, self.rationale))
            ):
                raise ValueError
        elif self.action != "history" and not self.lesson_id:
            raise ValueError
        return self


def current(db, job, agent):
    if not agent.can("ui_ux", "ui_design_handoff"):
        return []
    rows = db.execute(
        """SELECT l.*,j.sha,j.run_id,j.artifact,
        p.specification,p.digest,p.preview_digest,d.digest AS approved
        FROM ai_ui_lessons l JOIN ai_ui_design_proposals p USING(proposal_id)
        JOIN ai_ui_design_decisions d USING(proposal_id) JOIN ai_agent_jobs j USING(run_id)
        WHERE j.owner_id=%s AND j.project=%s AND j.repository_id=%s AND j.ref=%s AND j.sha=%s
        AND j.scope_hash=%s AND j.scenario_digest=%s AND j.skill='ui_inspection'
        AND j.expires_at>now() AND p.expires_at>now() AND l.expires_at>now()
        AND l.state='published' AND d.decision='approve'
        AND NOT EXISTS(SELECT FROM ai_ui_design_proposals WHERE parent_id=p.proposal_id)
        AND (j.artifact->>'screenshot' IS NULL OR EXISTS(SELECT FROM ai_ui_screenshots s
        WHERE s.run_id=j.run_id AND s.handle::text=j.artifact->>'screenshot'))
        ORDER BY l.reviewed_at DESC""",
        tuple(
            job[k]
            for k in (
                "owner_id",
                "project",
                "repository_id",
                "ref",
                "sha",
                "scope_hash",
                "scenario_digest",
            )
        ),
    ).fetchall()
    result = []
    for row in rows:
        spec = row.pop("specification")
        artifact = row.pop("artifact")
        if broker.digest(artifact) != spec["source"]["artifact"]:
            continue
        item = designs.evidence(artifact, [row["finding"]])[0]
        row["component"] = item.get("element", item.get("component", "chat"))
        row["rule"] = item["rule"]
        if not agent.can("ui_ux", "ui_" + spec["kind"]):
            continue
        try:
            designs.verify(dict(row, specification=spec), row.pop("approved"))
        except designs.Conflict:
            continue
        row.pop("preview_digest")
        result.append(row)
    return result


def run(db, owner, subject, agent, config, run_id, q, approver):
    if not agent.can("ui_ux", "ui_design_handoff"):
        raise Unavailable
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(45573013)")
        review = designs.run(
            db,
            owner,
            subject,
            agent,
            config,
            run_id,
            designs.Request(action="review", proposal_id=q.proposal_id, digest=q.digest),
            approver,
        )
        if review["decision"] != "approve":
            raise Unavailable
        job = db.execute("SELECT * FROM ai_agent_jobs WHERE run_id=%s", (run_id,)).fetchone()
        if q.action == "history":
            return {
                "lessons": db.execute(
                    "SELECT * FROM ai_ui_lessons WHERE proposal_id=%s"
                    " ORDER BY consent_at DESC LIMIT 100",
                    (q.proposal_id,),
                ).fetchall()
            }
        if q.action in ("suggest", "approve") and review["superseded"]:
            raise designs.Conflict
        if q.action == "suggest":
            if not any(f["fingerprint"] == q.finding for f in review["current_evidence"]):
                raise Unavailable
            row = db.execute(
                """INSERT INTO ai_ui_lessons
                (proposal_id,finding,kind,guidance,rationale,author,expires_at)
                VALUES(%s,%s,%s,%s,%s,%s,least(%s,now()+make_interval(hours=>%s)))
                ON CONFLICT(proposal_id,finding,kind,guidance,rationale)
                DO UPDATE SET author=ai_ui_lessons.author
                RETURNING *""",
                (
                    q.proposal_id,
                    q.finding,
                    q.kind,
                    q.guidance,
                    q.rationale,
                    subject,
                    review["expires_at"],
                    q.hours,
                ),
            ).fetchone()
        else:
            row = db.execute(
                "SELECT *, expires_at<=now() AS expired FROM ai_ui_lessons"
                " WHERE proposal_id=%s AND lesson_id=%s FOR UPDATE",
                (q.proposal_id, q.lesson_id),
            ).fetchone()
            if not row:
                raise Unavailable
        if q.action in ("withdraw", "delete"):
            if row["author"] != subject:
                raise Unavailable
            if q.action == "delete":
                db.execute("DELETE FROM ai_ui_lessons WHERE lesson_id=%s", (q.lesson_id,))
                return {"deleted": True}
            return db.execute(
                "UPDATE ai_ui_lessons SET state='withdrawn',"
                "withdrawn_at=coalesce(withdrawn_at,now())"
                " WHERE lesson_id=%s RETURNING *",
                (q.lesson_id,),
            ).fetchone()
        previous = [
            r["lesson_id"]
            for r in current(db, job, agent)
            if r["finding"] == row["finding"]
            and r["kind"] == row["kind"]
            and r["lesson_id"] != row["lesson_id"]
        ]
        if q.action == "suggest":
            return dict(row, conflicts=previous)
        if not approver:
            raise Unavailable
        state = "published" if q.action == "approve" else "rejected"
        if row["expired"] or row["state"] not in ("pending", state):
            raise designs.Conflict
        if row["state"] == state:
            row.pop("expired")
            return row
        if state == "published":
            if previous != ([q.supersedes] if q.supersedes else []):
                raise designs.Conflict
            if previous:
                db.execute(
                    "UPDATE ai_ui_lessons SET state='superseded' WHERE lesson_id=%s",
                    (q.supersedes,),
                )
        return db.execute(
            """UPDATE ai_ui_lessons SET state=%s,reviewer=%s,reviewed_at=now(),supersedes=%s
          WHERE lesson_id=%s RETURNING *""",
            (state, subject, q.supersedes if state == "published" else None, q.lesson_id),
        ).fetchone()
