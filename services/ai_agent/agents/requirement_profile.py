"""Project policy snapshots and deterministic local term resolution."""

import json
import re
from hashlib import sha256
from typing import Annotated
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..rag import requirements
from ..storage import chat

Name = Annotated[str, Field(min_length=1, max_length=80, pattern=r"^[^\x00-\x1f]+$")]
Term = Annotated[str, Field(pattern=r"^[\w][\w./-]{0,63}$")]
Description = Annotated[str, Field(min_length=1, max_length=500, pattern=r"^[^\x00-\x1f]+$")]
Revision = Annotated[int, Field(strict=True, gt=0, le=2147483647)]


class Denied(Exception):
    pass


class Refresh(Exception):
    pass


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Stakeholder(Strict):
    role: Name
    responsibility: Description


class Guidance(Strict):
    document_id: UUID
    revision: Revision
    edition: Name
    kind: Term


def canonical_name(glossary, aliases, term):
    names = {s.casefold(): s for s in (*glossary, *aliases)}
    seen = set()
    while True:
        key = names.get(term.casefold())
        if not key or key in seen:
            raise ValueError("Unknown term or alias cycle")
        if key in glossary:
            return key
        seen.add(key)
        term = aliases[key]


class Policy(Strict):
    glossary: dict[Term, Description] = Field(min_length=1, max_length=200)
    aliases: dict[Term, Term] = Field(default_factory=dict, max_length=200)
    units: dict[Term, Name] = Field(default_factory=dict, max_length=200)
    stakeholders: dict[Name, Stakeholder] = Field(min_length=1, max_length=80)
    decision_owner: Name
    review_roles: list[Name] = Field(min_length=1, max_length=40)
    mandatory_fields: list[Name] = Field(min_length=1, max_length=64)
    id_format: str = Field(pattern=r"^[A-Z][A-Z0-9_-]{0,30}-#{1,10}$")
    guidance: list[Guidance] = Field(default_factory=list, max_length=50)
    precedence: list[str] = Field(default_factory=list, max_length=6)

    @model_validator(mode="before")
    @classmethod
    def unique_keys(cls, data):
        if isinstance(data, dict):
            for field in ("glossary", "aliases", "units", "stakeholders"):
                mapping = data.get(field)
                if isinstance(mapping, dict) and any(
                    not isinstance(k, str) or k != k.strip() for k in mapping
                ):
                    raise ValueError("Use exact policy keys without surrounding whitespace")
        return data

    @model_validator(mode="after")
    def validate_policy(self):
        terms = [*self.glossary, *self.aliases]
        for names in (
            terms,
            self.review_roles,
            self.mandatory_fields,
            self.stakeholders,
            self.units,
        ):
            if len({n.casefold() for n in names}) != len(names):
                raise ValueError("Duplicate policy name")
        roles = {s.role for s in self.stakeholders.values()}
        if self.decision_owner not in self.stakeholders or not set(self.review_roles) <= roles:
            raise ValueError("Unknown decision owner or reviewer role")
        for alias in self.aliases:
            self.canonical(alias)
        assigned = {}
        for term, unit in self.units.items():
            key = self.canonical(term)
            if assigned.setdefault(key, unit) != unit:
                raise ValueError("Conflicting units")
        self.units = assigned
        kinds = {g.kind for g in self.guidance}
        if (
            len({g.document_id for g in self.guidance}) != len(self.guidance)
            or not kinds <= requirements.USES.keys()
            or set(self.precedence) != kinds
            or len(self.precedence) != len(kinds)
        ):
            raise ValueError("Each source class needs exactly one priority")
        ranks = {
            "decision": 0,
            "baseline": 0,
            "glossary": 1,
            "interface": 1,
            "standard": 2,
            "template": 3,
        }
        priority = [ranks[k] for k in self.precedence]
        if priority != sorted(priority):
            raise ValueError("Guidance cannot supersede project authority")
        return self

    def canonical(self, term):
        return canonical_name(self.glossary, self.aliases, term)

    def resolve(self, terms):
        result = {}
        for term in terms:
            try:
                key = self.canonical(term)
            except ValueError:
                result[term] = {"status": "unknown"}
                continue
            result[term] = {
                "term": key,
                "definition": self.glossary[key],
                "unit": self.units.get(key),
            }
        return result


class Change(Strict):
    expected_revision: int = Field(strict=True, ge=0, le=2147483646)
    policy: Policy


class Resolve(Strict):
    profile_revision: Revision
    terms: list[Term] = Field(min_length=1, max_length=100)


def latest(db, project, revision=None):
    return db.execute(
        """SELECT project,profile_id,revision,digest,policy,created_at FROM ai_req_profiles
           WHERE project=%s AND (%s::int IS NULL OR revision=%s)
           ORDER BY revision DESC LIMIT 1""",
        (project, revision, revision),
    ).fetchone()


def check_guidance(db, options, owner, agent, policy):
    if not policy.guidance:
        return
    if not any(requirements.permitted(agent, k) for k in requirements.SKILLS):
        raise Denied
    active = {r["document_id"]: r for r in requirements.active(db, options, owner, agent, None)}
    for pin in policy.guidance:
        row = active.get(pin.document_id)
        if not row or (row["revision"], row["version"], row["requirement"]["kind"]) != (
            pin.revision,
            pin.edition,
            pin.kind,
        ):
            raise Denied


def read(db, options, owner, subject, agent, *, revision=None, expected=None):
    if not agent or not agent.skills.get("requirement") or agent.id == "general":
        raise Denied
    head = latest(db, agent.id)
    if not head:
        if revision is not None:
            raise Denied
        if expected:
            raise Refresh
        return None
    if subject not in head["policy"]["stakeholders"]:
        raise Denied
    if expected is not None and expected != head["revision"]:
        raise Refresh
    row = latest(db, agent.id, revision) if revision is not None else head
    if not row or subject not in row["policy"]["stakeholders"]:
        raise Denied
    policy = Policy.model_validate(row["policy"])
    check_guidance(db, options, owner, agent, policy)
    return {**row, "active_revision": head["revision"]}


def identity(row):
    return {k: row[k] for k in ("project", "profile_id", "revision", "digest")}


def save(db, options, owner, subject, agent, change, key):
    project = agent.id
    data = change.policy.model_dump(mode="json")
    digest = sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    with db.transaction():
        if not db.execute(
            "SELECT pg_try_advisory_xact_lock(hashtextextended(%s,0)) AS ok",
            ("requirement:" + project,),
        ).fetchone()["ok"]:
            raise chat.Conflict
        head = latest(db, project)
        if head and subject not in head["policy"]["stakeholders"]:
            raise Denied
        prior = db.execute(
            """SELECT project,profile_id,revision,digest FROM ai_req_profiles
            WHERE project=%s AND created_by=%s AND operation_key=%s""",
            (project, owner, key),
        ).fetchone()
        if prior:
            if prior["digest"] != digest or prior["revision"] != change.expected_revision + 1:
                raise chat.Conflict
            return prior
        if (head["revision"] if head else 0) != change.expected_revision:
            raise Refresh
        if change.policy.guidance:
            chat.lock(db, f"documents:{owner}")
            check_guidance(db, options, owner, agent, change.policy)
        return db.execute(
            """INSERT INTO ai_req_profiles
            (project,profile_id,revision,policy,digest,created_by,operation_key)
            VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING project,profile_id,revision,digest""",
            (
                project,
                head["profile_id"] if head else uuid4(),
                change.expected_revision + 1,
                Jsonb(data),
                digest,
                owner,
                key,
            ),
        ).fetchone()


def session_policy(db, options, owner, subject, agent, sid):
    # A concurrent edit must wait for this bounded review to finish or retry.
    db.execute(
        "SELECT pg_advisory_lock_shared(hashtextextended(%s,0))", ("requirement:" + agent.id,)
    )
    pin = db.execute(
        """SELECT revision FROM ai_req_session_profiles
        WHERE session_id=%s AND project=%s""",
        (sid, agent.id),
    ).fetchone()
    return read(db, options, owner, subject, agent, expected=pin["revision"] if pin else 0)


def binding(row, message):
    known = {s.casefold() for s in (*row["policy"]["glossary"], *row["policy"]["aliases"])}
    terms = dict.fromkeys(
        t for t in re.findall(r"[\w./-]+", message) if t.rstrip(".").casefold() in known
    )
    return {
        "project": row["project"],
        "revision": row["revision"],
        "terms": [t.rstrip(".") for t in terms],
    }


def analysis(row, terms):
    policy = Policy.model_validate(row["policy"])
    return {
        **identity(row),
        "terms": policy.resolve(terms),
        "decision_owner": policy.decision_owner,
        "review_roles": policy.review_roles,
        "mandatory_fields": policy.mandatory_fields,
        "id_format": policy.id_format,
        "precedence": policy.precedence,
        "guidance": row["policy"]["guidance"],
    }
