"""Opt-in project governance. Never add grants to a native profile."""

import json
from hashlib import sha256
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..storage.chat import Conflict

ACTIONS = {
    "policy.read",
    "dashboard.read",
    "reports.read",
    "reports.export",
    "evaluation.review",
    "plan.preview",
    "plan.execute",
    "plan.cancel",
    "lessons.read",
    "lessons.propose",
    "lessons.review",
    "lessons.withdraw",
    "trace.read",
    "trace.confirm",
    "trace.export",
    "impact.read",
    "incidents.read",
    "tests.read",
    "builds.read",
    "repository.read",
    "code.read",
    "experience.read",
    "interfaces.read",
    "requirements.read",
    "sources.search",
    "sources.publish",
    "terms.read",
    "terms.publish",
    "architecture.read",
    "architecture.propose",
}


class Denied(Exception):
    pass


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    configuration_version: str = Field(pattern="^[0-9a-f]{64}$")


class Change(Query):
    intent: Literal["propose", "approve", "apply"]
    expected_revision: int = Field(ge=0, le=2147483646)
    decision_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")

    @model_validator(mode="after")
    def decision(self):
        if (self.intent == "propose") != (self.decision_id is None):
            raise ValueError
        return self


class Policy(Change):
    actions: list[str] = Field(max_length=32)

    @model_validator(mode="after")
    def validate_actions(self):
        if len(set(self.actions)) != len(self.actions) or set(self.actions) - ACTIONS:
            raise ValueError
        self.actions.sort()
        return self


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def head(db, agent):
    if agent.id == "general":
        return 0, []
    row = db.execute(
        """SELECT revision,configuration,actions FROM ai_project_policy
        WHERE project=%s ORDER BY revision DESC LIMIT 1""",
        (agent.id,),
    ).fetchone()
    if not row or row["configuration"] != agent.configuration_version:
        return 0, []
    return row["revision"], row["actions"]


def review(db, agent, owner, operation, payload, key, admin, approver, reviewers, revision, apply):
    """Caller holds project transaction lock. Bind retries to the exact request."""
    project = agent.id
    approving = payload.intent == "approve"
    if not (approver if approving else admin):
        raise Denied
    body = payload.model_dump(mode="json", exclude={"intent", "decision_id"})
    fingerprint = digest([project, operation, revision, body])
    receipt = digest([fingerprint, payload.intent, payload.decision_id])
    old = db.execute(
        """SELECT digest,decision_id FROM ai_project_receipts
        WHERE project=%s AND actor=%s AND operation_key=%s""",
        (project, owner, key),
    ).fetchone()
    if old:
        if old["digest"] != receipt:
            raise Conflict
        return old["decision_id"].hex
    if payload.intent == "propose":
        decision = uuid4()
        db.execute(
            """INSERT INTO ai_project_decisions(decision_id,project,proposer,digest)
            VALUES(%s,%s,%s,%s)""",
            (decision, project, owner, fingerprint),
        )
    else:
        row = db.execute(
            """SELECT d.*,p.subject FROM ai_project_decisions d
            LEFT JOIN ai_principals p ON d.reviewer=p.owner_id
            WHERE project=%s AND decision_id=%s AND expires_at>clock_timestamp()
            AND NOT applied""",
            (project, payload.decision_id),
        ).fetchone()
        if not row or row["digest"] != fingerprint:
            raise Conflict
        decision = row["decision_id"]
        if approving:
            if row["proposer"] == owner or row["reviewer"]:
                raise Denied
            db.execute(
                "UPDATE ai_project_decisions SET reviewer=%s WHERE decision_id=%s",
                (owner, decision),
            )
        else:
            if (
                row["proposer"] != owner
                or row["subject"] not in reviewers
                or (agent.subjects is not None and row["subject"] not in agent.subjects)
            ):
                raise Denied
            apply(decision)
            db.execute(
                "UPDATE ai_project_decisions SET applied=true WHERE decision_id=%s", (decision,)
            )
    db.execute(
        "INSERT INTO ai_project_receipts VALUES(%s,%s,%s,%s,%s)",
        (project, owner, key, receipt, decision),
    )
    return decision.hex


def policy(db, agent, owner, payload, key, admin, approver, reviewers, skills):
    history = db.execute(
        """SELECT revision,configuration,actions,created_at FROM ai_project_policy
        WHERE project=%s ORDER BY revision DESC LIMIT 25""",
        (agent.id,),
    ).fetchall()
    latest = history[0]["revision"] if history else 0
    revision, actions = head(db, agent)
    decision = None
    if isinstance(payload, Policy):

        def save(identifier):
            if latest != payload.expected_revision:
                raise Conflict
            db.execute(
                """INSERT INTO ai_project_policy(project,revision,configuration,actions,decision_id)
                VALUES(%s,%s,%s,%s,%s)""",
                (agent.id, latest + 1, agent.configuration_version, payload.actions, identifier),
            )

        if latest != payload.expected_revision and payload.intent != "apply":
            raise Conflict
        decision = review(
            db, agent, owner, "policy", payload, key, admin, approver, reviewers, 0, save
        )
        return {"decision_id": decision, "intent": payload.intent}
    return {
        "revision": latest,
        "actions": actions,
        "history": history,
        "skills": skills,
        "administrator": admin,
        "approver": approver,
        "catalog": sorted(ACTIONS),
        "reason": ""
        if actions
        else ("Configuration changed" if latest and not revision else "Policy disabled"),
    }
