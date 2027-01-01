"""Synchronous, one-level requests for approved specialist evidence only."""

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid5

from pydantic import AwareDatetime, Field, TypeAdapter, ValidationError, model_validator

from ..storage import chat, documents
from ..storage import requirement_records as records
from . import requirement_traceability as trace
from .requirement_conflicts import Pin, Request
from .requirement_profile import Denied, Description, Name, Strict

Role = Literal[
    "git",
    "react_express",
    "ui_ux",
    "research",
    "cpp",
    "csharp",
    "dotnet",
    "api",
    "excel",
    "cicd",
    "reviewer",
]
# A role never selects its own tool. All adapters consume existing evidence.
READS = {
    "git": ("git_file_read", "commit"),
    "react_express": ("web_review", "commit"),
    "ui_ux": ("ui_review", "design"),
}


class Target(Strict):
    role: Role
    key: Name
    digest: trace.Digest


class Review(Request):
    source: Pin
    purpose: Literal["implementation_review"]
    approved: bool = Field(strict=True)
    deadline: AwareDatetime
    tasks: list[Target] = Field(min_length=1, max_length=5)

    @model_validator(mode="after")
    def unique(self):
        if not self.approved:
            raise ValueError("Explicit approval required")
        if len({t.role for t in self.tasks}) != len(self.tasks):
            raise ValueError("One request per role")
        return self


class Observation(Target):
    """Operator-approved findings on a particular requirement and artifact."""

    project: Name
    subject: Name
    source: Pin
    conclusion: Literal["supports", "contradicts", "uncertain"]
    observation: Description
    trace_id: Name
    usage_ids: list[UUID] = Field(default_factory=list, max_length=8)
    expires: AwareDatetime


def read(resolver, source, task, config):
    role = task.role
    if role not in READS:
        return {"state": "unavailable" if resolver.agent.skills.get(role) else "denied"}
    skill, kind = READS[role]
    if not resolver.agent.can(role, skill) or (
        kind == "commit" and not resolver.agent.can("git", "git_file_read")
    ):
        return {"state": "denied"}
    evidence = resolver.resolve(task.key)
    if evidence["kind"] != kind or not evidence["current"] or evidence["digest"] != task.digest:
        raise documents.MissingDocument
    if kind == "commit" and evidence["end"] - evidence["start"] >= 200:
        raise documents.MissingDocument
    if role == "react_express" and not evidence["path"].endswith(
        (".js", ".jsx", ".tsx", ".ts", ".mjs", ".cjs")
    ):
        return {"state": "unavailable"}
    item = {"state": "complete", "skill": skill, "citation": evidence, "usage_ids": []}
    if role == "git":
        item["observation"] = "Confirmed the assigned commit, path and line range."
        return item
    try:
        observations = TypeAdapter(list[Observation]).validate_json(
            config.get("AI_REQUIREMENT_OBSERVATIONS", "[]")
        )
    except ValidationError:
        return {"state": "unavailable"}
    matches = [
        o
        for o in observations
        if o.role == role
        and o.project == resolver.scope[1]
        and o.subject == resolver.subject
        and o.key == task.key
        and o.digest == task.digest
        and o.source == source
        and o.expires > datetime.now(UTC)
    ]
    if len(matches) != 1:
        return {"state": "unavailable"}
    match = matches[0]
    if match.usage_ids:
        rows = resolver.db.execute(
            """SELECT u.usage_id FROM ai_agent_token_usage u
            JOIN ai_workflows w USING(owner_id,workflow_id)
            JOIN ai_sessions s USING(owner_id,session_id)
            WHERE u.owner_id=%s AND s.agent_id=%s AND NOT s.playground
            AND u.agent_role=%s AND u.request_id=%s AND u.usage_id=ANY(%s)""",
            (*resolver.scope, role, match.trace_id, match.usage_ids),
        ).fetchall()
        if len(rows) != len(match.usage_ids):
            raise documents.MissingDocument
    item.update(
        match.model_dump(
            mode="json", include={"conclusion", "observation", "trace_id", "usage_ids"}
        )
    )
    return item


def collect(db, scope, payload, profile, record_id, *, resolve, config):
    records.selection(db, scope, [payload.source], payload.profile_revision)
    agent = resolve().agent
    results = []
    tasks = []
    for task in payload.tasks:
        resolver = resolve()
        if resolver.agent.configuration_version != agent.configuration_version:
            raise Denied
        tasks.append(
            {
                "parent_id": record_id,
                "request_id": str(uuid5(UUID(record_id), task.role)),
                "role": task.role,
                "operation": READS[task.role][0] if task.role in READS else None,
                "key": task.key,
                "digest": task.digest,
            }
        )
        if datetime.now(UTC) >= payload.deadline:
            result = {"state": "timed_out"}
        else:
            try:
                result = read(resolver, payload.source, task, config)
            except documents.MissingDocument:
                result = {"state": "unavailable"}
            except TimeoutError:
                result = {"state": "timed_out"}
            if datetime.now(UTC) >= payload.deadline:
                result = {"state": "timed_out"}
        results.append({"role": task.role, **result})
    conclusions = {r.get("conclusion") for r in results}
    conflict = {"supports", "contradicts"} <= conclusions
    return {
        "workflow_id": record_id,
        "project": scope[1],
        "agent_version": agent.configuration_version,
        "purpose": payload.purpose,
        "members": [payload.source.model_dump(mode="json")],
        "deadline": payload.deadline.isoformat(),
        "max_calls": 0,
        "token_budget": 0,
        "evidence_budget": len(results),
        "tasks": tasks,
        "results": results,
        "conflict": conflict,
        "state": "partial"
        if conflict or any(r["state"] != "complete" for r in results)
        else "complete",
        "usage_ids": sorted({uid for r in results for uid in r.get("usage_ids", [])}),
    }


def verify(db, scope, payload, result, resolve, config, *, replay):
    records.selection(db, scope, [payload.source], payload.profile_revision)
    for task, row in zip(payload.tasks, result["results"], strict=True):
        resolver = resolve()
        if result["agent_version"] != resolver.agent.configuration_version:
            raise Denied
        if row["state"] == "complete":
            # Collection already discarded late results. Recheck access even when
            # a later task exhausted the budget, but never replay expired evidence.
            if replay and datetime.now(UTC) >= payload.deadline:
                raise chat.Conflict
            try:
                current = read(resolver, payload.source, task, config)
            except TimeoutError:
                raise chat.Conflict from None
            if row != {"role": task.role, **current}:
                raise Denied
