"""Versioned project definitions backed by exact approved glossary excerpts."""

import re
from typing import Annotated

from psycopg.types.json import Jsonb
from pydantic import Field, model_validator

from ..rag.project_knowledge import Pin, normalize
from ..storage.chat import Conflict
from . import project_policy as policy
from .requirement_profile import Description, Term, canonical_name

KEY = r"[a-z][a-z0-9_-]{0,63}"
Label = Annotated[str, Field(pattern=r"^[\w][\w ./-]{0,79}$")]
UNITS = {
    "ms": ("time", 1),
    "s": ("time", 1000),
    "min": ("time", 60000),
    "B": ("size", 1),
    "KiB": ("size", 1024),
    "MiB": ("size", 1048576),
}


def convert(value, unit, target):
    if unit not in UNITS or target not in UNITS or UNITS[unit][0] != UNITS[target][0]:
        raise ValueError("Incompatible units")
    return value * UNITS[unit][1] / UNITS[target][1]


class Definition(policy.Change):
    namespace: Term
    canonical: Label
    aliases: list[Label] = Field(max_length=16)
    definition: Description
    unit: Term | None = None
    source: Pin

    @model_validator(mode="after")
    def unique(self):
        if len(set(self.names)) != len(self.names):
            raise ValueError("Duplicate or circular alias")
        return self

    @property
    def names(self):
        return list(map(normalize, [self.canonical, *self.aliases]))


class Resolve(policy.Query):
    terms: list[Label] = Field(min_length=1, max_length=20)
    namespace: Term | None = None
    value: float | None = Field(default=None, allow_inf_nan=False, ge=-1e15, le=1e15)
    target_unit: Term | None = None

    @model_validator(mode="after")
    def paired(self):
        if (self.value is None) != (self.target_unit is None):
            raise ValueError
        return self


def schema(method, path):
    if method == "PUT" and re.fullmatch("terms/" + KEY, path):
        return Definition
    if method == "POST" and path == "terms/resolve":
        return Resolve


def publish(ctx, path, payload):
    ctx.require("terms.publish")
    key = path.split("/")[1]

    def save(decision):
        pin = payload.source
        evidence = pin.read(ctx, "glossary")
        if payload.definition not in evidence["excerpt"]:
            raise Conflict
        latest = ctx.db.execute(
            """SELECT DISTINCT ON (term_id) * FROM ai_project_terms
            WHERE project=%s ORDER BY term_id,revision DESC""",
            (ctx.agent.id,),
        ).fetchall()
        previous = 0
        for row in latest:
            if row["term_id"] == key:
                # A private definition cannot be overwritten by a different owner.
                if (
                    str(row["document_id"]) != pin.document_id
                    and str(row["document_id"]) not in ctx.visible()
                ):
                    raise policy.Denied
                previous = row["revision"]
                if row["entry"]["unit"] != payload.unit:
                    try:
                        convert(1, row["entry"]["unit"], payload.unit)
                    except ValueError:
                        raise Conflict from None
            elif row["namespace"] == normalize(payload.namespace) and set(row["names"]) & set(
                payload.names
            ):
                raise Conflict
        if previous != payload.expected_revision:
            raise Conflict
        entry = payload.model_dump(
            include={"namespace", "canonical", "definition", "aliases", "unit", "source"}
        )
        ctx.db.execute(
            """INSERT INTO ai_project_terms(project,term_id,revision,namespace,names,
            document_id,binding_revision,ordinal,entry,decision_id)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (
                ctx.agent.id,
                key,
                previous + 1,
                normalize(payload.namespace),
                payload.names,
                pin.document_id,
                pin.binding_revision,
                pin.ordinal,
                Jsonb(entry),
                decision,
            ),
        )

    return ctx.write(path, payload, save)


def candidates(db, project, docs, namespace=None):
    rows = db.execute(
        """SELECT * FROM (SELECT DISTINCT ON (term_id) * FROM ai_project_terms
        WHERE project=%s ORDER BY term_id,revision DESC) t
        WHERE document_id=ANY(%s::uuid[]) ORDER BY namespace,term_id""",
        (project, list(docs)),
    ).fetchall()
    for row in rows:
        if namespace and row["namespace"] != normalize(namespace):
            continue
        doc = docs[str(row["document_id"])]
        if doc["revision"] != row["binding_revision"]:
            continue
        yield row, doc


def resolve(ctx, payload):
    ctx.require("terms.read")
    docs = ctx.visible()
    rows = list(candidates(ctx.db, ctx.agent.id, docs, payload.namespace))
    items, gaps, pins = [], [], []
    for term in payload.terms:
        matches = []
        for row, doc in rows:
            if normalize(term) not in row["names"]:
                continue
            entry = row["entry"]
            names = row["names"]
            canonical = canonical_name(
                names[:1], dict.fromkeys(names[1:], names[0]), normalize(term)
            )
            if canonical != normalize(entry["canonical"]):
                raise Conflict
            pin = entry["source"]
            ref = {
                **pin,
                "source": doc["source"],
                "revision": doc["document_revision"],
                "digest": doc["digest"],
            }
            match = {
                **entry,
                "source": ref,
                "revision": row["revision"],
                "id": row["term_id"],
                "effective": row["created_at"],
                "expires": doc["expires_at"],
            }
            matches.append(match)
            pins.append(ref)
        if len(matches) > 25:
            gaps.append("More than 25 meanings. Specify a namespace.")
        if len(matches) == 1 and payload.target_unit:
            matches[0]["converted"] = convert(
                payload.value, matches[0]["unit"], payload.target_unit
            )
        state = "unknown" if not matches else "clarify" if len(matches) > 1 else "resolved"
        if state != "resolved":
            gaps.append(state)
        items.append({"term": term, "status": state, "candidates": matches[:25]})
    if ctx.visible() != docs or rows != list(
        candidates(ctx.db, ctx.agent.id, docs, payload.namespace)
    ):
        raise Conflict
    return {"items": items, "evidence": pins[:100], "gaps": gaps}


def expand(db, agent, docs, query, namespace=None):
    """Only one hop. Multiple meanings always stop before retrieval."""
    text = normalize(query)
    additions = {}
    for row, doc in candidates(db, agent.id, docs, namespace):
        for name in row["names"]:
            if re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text):
                if name in additions:
                    return None, []
                additions[name] = {
                    "canonical": row["entry"]["canonical"],
                    "namespace": row["entry"]["namespace"],
                    "term_id": row["term_id"],
                    "term_revision": row["revision"],
                    **row["entry"]["source"],
                    "revision": doc["document_revision"],
                    "digest": doc["digest"],
                }
    pins = list({r["term_id"]: r for r in additions.values()}.values())[:5]
    return " ".join([query, *(r["canonical"] for r in pins)]), pins
