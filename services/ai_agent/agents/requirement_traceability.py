"""Confirmed links to exact versions, resolved against current server grants."""

from collections import defaultdict
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from ..git import browse, connections
from ..git.policy import permits
from ..storage import chat, documents
from ..storage import requirement_records as records
from .requirement_conflicts import Pin, Request
from .requirement_profile import Description, Name

SKILLS = ("requirement_linking", "traceability_analysis", "coverage_analysis")
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class Artifact(BaseModel):
    """Trusted operator inventory. No HTTP route accepts an artifact."""

    model_config = ConfigDict(extra="forbid")
    project: Name
    subjects: list[Name]
    key: Name
    kind: Literal["design", "commit", "case", "run", "build", "release", "defect"]
    digest: Digest
    revision: Name
    current: bool = True
    expires: AwareDatetime | None = None
    repository: UUID | None = None
    ref: Name | None = None
    path: Description | None = None
    start: int = Field(default=1, ge=1)
    end: int = Field(default=1, ge=1)
    build: Name | None = None
    case: Name | None = None
    case_digest: Digest | None = None
    environment: Name | None = None
    observed: AwareDatetime | None = None
    outcome: Literal["passed", "failed", "unavailable"] | None = None

    @model_validator(mode="after")
    def complete(self):
        if self.kind in ("build", "release", "defect") and not (
            self.build
            and self.expires
            and self.observed
            and self.environment
            and (self.kind != "build" or self.build == "sha256:" + self.digest)
        ):
            raise ValueError("Incomplete lifecycle pin")
        if self.kind == "run" and not all(
            (
                self.build,
                self.case,
                self.case_digest,
                self.environment,
                self.observed,
                self.outcome,
                self.expires,
            )
        ):
            raise ValueError("Incomplete run")
        if self.kind == "commit" and not (
            self.repository
            and self.ref
            and self.path
            and self.start <= self.end
            and len(self.revision) == 40
        ):
            raise ValueError("Incomplete source pin")
        return self


class Link(Request):
    source: Pin
    relation: Literal[
        "requires",
        "refines",
        "duplicates",
        "conflicts",
        "design",
        "commit",
        "case",
        "run",
        "criterion",
    ]
    target: Pin | None = None
    artifact: Name | None = None
    digest: Digest | None = None
    story: UUID | None = None
    criterion: Description | None = None
    rationale: Description

    @model_validator(mode="after")
    def typed(self):
        if self.relation in ("requires", "refines", "duplicates", "conflicts"):
            valid = (
                self.target
                and self.source != self.target
                and not any((self.artifact, self.digest, self.story, self.criterion))
            )
        elif self.relation == "criterion":
            valid = (
                self.story and self.criterion and not any((self.target, self.artifact, self.digest))
            )
        else:
            valid = (
                self.artifact and self.digest and not any((self.target, self.story, self.criterion))
            )
        if not valid:
            raise ValueError("Supply exactly one typed endpoint")
        return self


class Query(Request):
    baseline: UUID
    build: Name | None = None
    reverse: Description | None = None
    link: UUID | None = None
    export: bool = False


class Resolver:
    def __init__(self, db, scope, subject, agent, config):
        self.db, self.scope, self.subject, self.agent = db, scope, subject, agent
        try:
            items = TypeAdapter(list[Artifact]).validate_json(
                config.get("AI_REQUIREMENT_EVIDENCE", "[]")
            )
        except ValidationError:
            items = []
        self.items = {a.key: a for a in items if a.project == scope[1] and subject in a.subjects}
        if len(self.items) != sum(a.project == scope[1] and subject in a.subjects for a in items):
            self.items = {}
        self.cache = {}

    def resolve(self, key):
        if key in self.cache:
            return self.cache[key]
        a = self.items.get(key)
        if not a or (a.expires and a.expires <= datetime.now(UTC)):
            raise documents.MissingDocument
        current = a.current
        if a.kind == "commit":
            assigned = next(
                connections.assigned(self.db, self.scope[1], self.subject, identifier=a.repository),
                None,
            )
            if not assigned:
                raise documents.MissingDocument
            policy, adapter, skills = assigned
            if not (
                self.agent.can("git", "git_file_read")
                and "git_file_read" in skills
                and "git_file_read" in adapter.operations
                and a.ref in policy.refs
                and permits(policy, a.path)
            ):
                raise documents.MissingDocument
            try:
                current = current and adapter.resolve(a.ref) == a.revision
                if current and a.end > len(
                    browse.file_text(adapter, policy, a.revision, a.path).splitlines()
                ):
                    raise documents.MissingDocument
            except (connections.Unavailable, UnicodeError, OSError):
                raise documents.MissingDocument from None
        if a.kind == "run":
            case = self.items.get(a.case)
            if not case or case.kind != "case" or case.digest != a.case_digest:
                raise documents.MissingDocument
            current = (
                current and self.resolve(a.case)["current"] and a.observed <= datetime.now(UTC)
            )
        value = a.model_dump(mode="json", exclude={"subjects", "project"}, exclude_none=True)
        value["current"] = current
        self.cache[key] = value
        return value

    def endpoint(self, data):
        if data.get("target"):
            return "requirement/" + data["target"]["requirement_id"], None, True
        if data.get("story"):
            story = records.read(self.db, self.scope, "stories", data["story"])
            if not self.agent.can("requirement", "acceptance_criteria_generate") or not any(
                c["id"] == data["criterion"] and c["source"] == data["source"]
                for c in story["criteria"]
            ):
                raise documents.MissingDocument
            state = records.story_status(
                self.db, self.scope, data["story"], data["profile_revision"]
            )
            return "criterion/" + data["criterion"], None, state == "ready"
        value = self.resolve(data["artifact"])
        if value["kind"] != data["relation"]:
            raise documents.MissingDocument
        return (
            value["kind"] + "/" + value["key"],
            value,
            (value["current"] and data["digest"] == value["digest"]),
        )


def confirm(db, scope, payload, profile, record_id, *, resolver):
    data = payload.model_dump(mode="json", exclude_none=True)
    pins = [payload.source] + ([payload.target] if payload.target else [])
    rows = records.selection(db, scope, pins, payload.profile_revision)
    endpoint, _, current = resolver.endpoint(data)
    if not current:
        raise chat.Conflict
    return {**data, "endpoint": endpoint, "members": rows}


def coverage(ids, edges, build, partial=False):
    active = [e for e in edges if not e["stale"]]
    linked = {e["source"]["requirement_id"] for e in active} & ids
    plans = defaultdict(set)
    runs = defaultdict(set)
    for e in active:
        rid = e["source"]["requirement_id"]
        a = e.get("evidence") or {}
        if e["relation"] == "case":
            plans[rid].add((a["key"], a["digest"]))
        if e["relation"] == "run" and build and a["build"] == build:
            runs[rid, (a["case"], a["case_digest"])].add(a["outcome"])
    planned = set(plans) & ids
    verified = {r for r in planned if all(runs[r, c] == {"passed"} for c in plans[r])}
    return {
        "eligible": len(ids),
        "linked": len(linked),
        "planned": len(planned),
        "verified": 0 if partial else len(verified),
        "missing": sorted(ids - linked),
        "available": bool(ids) and not partial,
    }


def graph(db, scope, query, resolver):
    baseline = records.read(db, scope, "baselines", query.baseline)
    if baseline["profile_revision"] != query.profile_revision:
        raise chat.Conflict
    revisions = {r["requirement_id"]: r["revision"] for r in baseline["members"]}
    current = {
        str(r["requirement_id"]): r["revision"]
        for r in db.execute(
            """SELECT requirement_id,revision FROM ai_req_quality_peers
        WHERE owner_id=%s AND project=%s AND profile_revision=%s
        AND requirement_id=ANY(%s::uuid[])""",
            (*scope, query.profile_revision, list(revisions)),
        )
    }
    rows = db.execute(
        """SELECT receipt-'members' AS data,created_at FROM ai_req_records
        WHERE owner_id=%s AND project=%s AND kind='links'
        AND receipt->'source'->>'requirement_id'=ANY(%s)
        ORDER BY created_at DESC,record_id LIMIT 257""",
        (*scope, list(revisions)),
    ).fetchall()
    partial = len(rows) > 256
    edges = []
    seen = set()
    for row in rows[:256]:
        data = row["data"]
        rid = data["source"]["requirement_id"]
        if data["source"]["revision"] != revisions[rid]:
            continue
        target = data.get("target")
        if target and revisions.get(target["requirement_id"]) != target["revision"]:
            continue
        try:
            endpoint, evidence, live = resolver.endpoint(data)
        except documents.MissingDocument:
            partial = True
            continue
        key = (rid, data["relation"], endpoint)
        if key in seen:
            continue
        seen.add(key)
        stale = (
            not live
            or current.get(rid) != revisions[rid]
            or bool(target and current.get(target["requirement_id"]) != target["revision"])
        )
        edges.append(
            {
                **data,
                "evidence": evidence,
                "stale": stale,
                "confirmed_at": row["created_at"].isoformat(),
            }
        )
    cases, incomplete = reviewed_cases(db, scope, resolver, revisions, query.profile_revision)
    edges.extend(cases)
    partial |= incomplete
    totals = coverage(set(revisions), edges, query.build, partial)
    if query.reverse or query.link:
        edges = [
            e
            for e in edges
            if (not query.reverse or e["endpoint"] == query.reverse)
            and (not query.link or e["record_id"] == str(query.link))
        ]
        if not edges:
            raise documents.MissingDocument
    return {
        "baseline": str(query.baseline),
        "digest": baseline["digest"],
        "build": query.build,
        "members": baseline["members"],
        "edges": edges,
        "coverage": totals,
        "partial": partial,
    }


def reviewed_cases(db, scope, resolver, revisions, profile_revision):
    results = db.execute(
        """SELECT record_id,created_at,actor,receipt->>'story' AS story,
        c->'source' AS source,c->>'key' AS key,c->>'digest' AS digest,c->>'criterion' AS criterion
        FROM ai_req_records CROSS JOIN LATERAL jsonb_array_elements(receipt->'cases') AS c
        WHERE owner_id=%s AND project=%s AND kind='case-reviews'
        AND c->'source'->>'requirement_id'=ANY(%s) ORDER BY record_id,c->>'key' LIMIT 257""",
        (*scope, list(revisions)),
    ).fetchall()
    if results and not all(
        resolver.agent.can("requirement", s)
        for s in ("test_coverage_analysis", "test_case_generate", "acceptance_criteria_generate")
    ):
        return [], True
    active = {}
    edges = []
    for row in results[:256]:
        source = row["source"]
        if revisions[source["requirement_id"]] != source["revision"]:
            continue
        story = row["story"]
        if story not in active:
            active[story] = records.story_status(db, scope, story, profile_revision) == "ready"
        edges.append(
            {
                "record_id": str(row["record_id"]),
                "actor": str(row["actor"]),
                "confirmed_at": row["created_at"].isoformat(),
                "source": source,
                "relation": "case",
                "endpoint": "case/" + row["key"],
                "stale": not active[story],
                "evidence": {
                    "key": row["key"],
                    "digest": row["digest"],
                    "criterion": row["criterion"],
                    "kind": "case",
                    "story": story,
                },
            }
        )
    return edges, len(results) > 256
