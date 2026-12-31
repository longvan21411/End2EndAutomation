"""Bounded traversal of independently reviewed declarations, without inferred code links."""

import re
from collections import deque
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..rag.project_knowledge import ID
from ..storage import project_architecture as storage
from ..storage.chat import Conflict
from ..storage.documents import MissingDocument
from . import project_policy as policy
from .requirement_profile import Description, Name

KEY = r"[a-z][a-z0-9_-]{0,63}"
Identifier = Annotated[str, Field(pattern="^" + KEY + "$")]
Document = Annotated[str, Field(pattern="^" + ID + "$")]


class Declaration(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    ordinal: int = Field(ge=0, le=2147483647)


class Node(Declaration):
    id: Identifier
    kind: Literal["client", "service", "store", "external", "library", "interface", "worker"]
    responsibility: Description
    owner: Name | None = None
    interfaces: list[Name] = Field(default_factory=list, max_length=12)


class Edge(Declaration):
    origin: Identifier
    target: Identifier
    relation: Literal["calls", "reads", "writes", "depends_on", "publishes", "implements"]
    rationale: Description


class Map(policy.Change):
    document_id: Document
    binding_revision: int = Field(ge=1, le=2147483647)
    nodes: list[Node] = Field(min_length=1, max_length=100)
    edges: list[Edge] = Field(max_length=200)

    @model_validator(mode="after")
    def endpoints(self):
        ids = {n.id for n in self.nodes}
        links = set()
        if len(ids) != len(self.nodes):
            raise ValueError
        for e in self.edges:
            link = (e.origin, e.target, e.relation)
            if e.origin == e.target or link in links or {e.origin, e.target} - ids:
                raise ValueError
            links.add(link)
        return self


class Lookup(policy.Query):
    document_id: Document | None = None
    revision: str | None = Field(default=None, pattern=r"^[1-9][0-9]{0,9}$")
    depth: str = Field(default="1", pattern=r"^[0-4]$")


def schema(method, path):
    if method == "POST" and path == "components/proposals":
        return Map
    if method == "GET" and path == "components":
        return policy.Query
    if method == "GET" and re.fullmatch("components/" + KEY, path):
        return Lookup


def walk(root, edges, depth, limit=50):
    reached = {root}
    queue = deque([(root, 0)])
    truncated = False
    outgoing = {}
    for edge in edges:
        outgoing.setdefault(edge["origin"], []).append(edge)
    while queue:
        current, level = queue.popleft()
        for edge in outgoing.get(current, []):
            target = edge["target"]
            if target in reached:
                continue
            if level >= depth or len(reached) >= limit:
                truncated = True
                continue
            reached.add(target)
            queue.append((target, level + 1))
    included = [e for e in edges if {e["origin"], e["target"]} <= reached]
    return reached, included[:100], truncated or len(included) > 100


def chunks(ctx, doc, ordinals):
    rows = ctx.db.execute(
        """SELECT ordinal,excerpt,locator FROM ai_chunks WHERE document_id=%s
        AND revision=%s AND ordinal=ANY(%s::int[]) ORDER BY ordinal""",
        (doc["document_id"], doc["document_revision"], list(ordinals)),
    ).fetchall()
    if len(rows) != len(ordinals):
        raise Conflict
    return {
        r["ordinal"]: {
            **r,
            "document_id": str(doc["document_id"]),
            "source": doc["source"],
            "binding_revision": doc["revision"],
            "revision": doc["document_revision"],
            "digest": doc["digest"],
        }
        for r in rows
    }


def propose(ctx, payload):
    ctx.require("architecture.propose")

    def save(decision):
        doc = ctx.visible().get(payload.document_id)
        if (
            not doc
            or doc["category"] != "architecture"
            or doc["revision"] != payload.binding_revision
        ):
            raise policy.Denied
        pins = chunks(ctx, doc, {item.ordinal for item in [*payload.nodes, *payload.edges]})
        for node in payload.nodes:
            text = pins[node.ordinal]["excerpt"]
            if any(
                value and value not in text
                for value in [node.responsibility, node.owner, *node.interfaces]
            ):
                raise Conflict
        if any(edge.rationale not in pins[edge.ordinal]["excerpt"] for edge in payload.edges):
            raise Conflict
        storage.save(ctx.db, ctx.agent.id, payload, decision)
        if ctx.visible().get(payload.document_id) != doc:
            raise Conflict

    return ctx.write("components/proposals", payload, save)


def dispatch(ctx, path, payload):
    ctx.require("sources.search")
    if isinstance(payload, Map):
        return propose(ctx, payload)
    ctx.require("architecture.read")
    project = ctx.agent.id
    docs = {k: v for k, v in ctx.visible().items() if v["category"] == "architecture"}
    heads = storage.heads(ctx.db, project, docs)
    active = {k: v for k, v in heads.items() if v["binding_revision"] == docs[k]["revision"]}
    rows = storage.nodes(ctx.db, project, active)
    if path == "components":
        items = [
            {
                "id": r["description"]["id"],
                "document_id": str(r["document_id"]),
                "revision": r["revision"],
                "source": docs[str(r["document_id"])]["source"],
            }
            for r in rows[:100]
        ]
        result = {
            "items": items,
            "truncated": len(rows) > 100,
            "gaps": [] if items else ["No current component map"],
        }
    else:
        root = path.split("/")[1]
        choices = [str(r["document_id"]) for r in rows if r["description"]["id"] == root]
        if not payload.document_id and len(choices) > 1:
            raise Conflict
        did = payload.document_id or (choices[0] if choices else None)
        if did not in choices:
            raise MissingDocument
        revision = active[did]["revision"]
        if payload.revision and int(payload.revision) != revision:
            raise Conflict
        links = storage.edges(ctx.db, project, did, revision)
        reached, edges, truncated = walk(root, links, int(payload.depth))
        nodes = [
            r["description"]
            for r in rows
            if str(r["document_id"]) == did and r["description"]["id"] in reached
        ]
        evidence = chunks(ctx, docs[did], {v["ordinal"] for v in [*nodes, *edges]})
        gaps = []
        for node in nodes:
            if not node["owner"]:
                gaps.append("Unknown owner for " + node["id"])
            for r in rows:
                other = r["description"]
                if other["id"] == node["id"] and any(
                    other[key] != node[key]
                    for key in ("kind", "responsibility", "owner", "interfaces")
                ):
                    gaps.append("Conflicting declarations for " + node["id"])
                    break
        result = {
            "items": nodes,
            "edges": edges,
            "revision": revision,
            "document_id": did,
            "truncated": truncated,
            "gaps": gaps,
            "evidence": list(evidence.values()),
        }
    fresh = {k: v for k, v in ctx.visible().items() if v["category"] == "architecture"}
    if fresh != docs or storage.heads(ctx.db, project, docs) != heads:
        raise Conflict
    return result
