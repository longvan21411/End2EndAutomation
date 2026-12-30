"""Compare frozen statements and traverse only the visible evidence graph."""

from collections import defaultdict, deque
from time import monotonic
from typing import Literal
from uuid import UUID

from pydantic import Field

from ..storage import chat, requirement_drafts
from ..storage import requirement_records as records
from . import requirement_traceability as trace
from .requirement_classification import normalize
from .requirement_conflicts import Request, Selection, parse
from .requirement_extraction import EXCEPTION, Edit
from .requirement_profile import Description

SKILLS = ("requirement_compare", "change_impact_analysis", "change_request_generate")
ACCESS = (*SKILLS, *trace.SKILLS)


class Proposal(Selection):
    baseline: UUID
    rationale: Description
    risk: Description
    depth: int = Field(strict=True, default=4, ge=1, le=8)
    nodes: int = Field(strict=True, default=128, ge=1, le=256)


class Decision(Request):
    change: UUID
    digest: trace.Digest
    outcome: Literal["accept", "reject"]
    rationale: Description


def fields(text):
    skeleton = " ".join(text.strip(". ").casefold().split())
    constraints = normalize(text)["constraints"]
    for c in constraints:
        skeleton = skeleton.replace(c["original"].lower(), "#", 1)
    exception = EXCEPTION.search(text)
    return {
        "wording": text,
        "obligation": skeleton,
        "parsed": parse(text),
        "exception": text[exception.start() :] if exception else None,
        "constraints": constraints,
    }


def compare(before, after):
    left, right = fields(before), fields(after)

    def limits(side):
        return [
            (c["operator"], c["normalized_unit"], c["normalized_value"])
            for c in side["constraints"]
        ]

    kind = "behavioral"
    if (
        not left["parsed"]
        or not right["parsed"]
        or any(not unit or not op for op, unit, _ in limits(left) + limits(right))
    ):
        kind = "uncertain"
    elif left["obligation"] == right["obligation"] and limits(left) == limits(right):
        kind = "editorial"
    return {
        "kind": kind,
        "before": left,
        "after": right,
        "changed": [k for k in left if left[k] != right[k]],
    }


def walk(edges, roots, depth, nodes):
    graph = defaultdict(set)
    for a, b in edges:
        graph[a].add(b)
        graph[b].add(a)
    queue = deque((r, 0) for r in sorted(roots))
    visited = {}
    partial = False
    deadline = monotonic() + 1
    while queue:
        node, level = queue.popleft()
        if node in visited:
            continue
        if len(visited) >= nodes or monotonic() > deadline:
            partial = True
            break
        visited[node] = level
        if level < depth:
            queue.extend((n, level + 1) for n in sorted(graph[node]) if n not in visited)
    partial |= any(other not in visited for node in visited for other in graph[node])
    return visited, partial


def propose(db, scope, payload, profile, record_id, *, resolver):
    view = trace.graph(
        db,
        scope,
        trace.Query(baseline=payload.baseline, profile_revision=payload.profile_revision),
        resolver,
    )
    rows = records.selection(db, scope, payload.members, payload.profile_revision)
    old = {r["requirement_id"]: r for r in view["members"]}
    new = {r["requirement_id"]: r for r in rows}
    removed = [r for k, r in old.items() if k not in new]
    if removed:
        records.selection(db, scope, records.pins(removed), payload.profile_revision)
    diffs = {}
    for rid in sorted(old.keys() | new.keys()):
        if rid not in old or rid not in new:
            diffs[rid] = {"kind": "added" if rid in new else "removed"}
        elif old[rid]["revision"] != new[rid]["revision"]:
            diffs[rid] = compare(old[rid]["wording"], new[rid]["wording"])
    if not diffs:
        raise chat.Conflict
    links = [("requirement/" + e["source"]["requirement_id"], e["endpoint"]) for e in view["edges"]]
    related = db.execute(
        """SELECT m.requirement_id::text,r.kind,r.record_id::text
        FROM ai_req_records r JOIN ai_req_record_members m USING(record_id)
        WHERE r.owner_id=%s AND r.project=%s AND r.kind IN ('stories','cases')
        AND m.requirement_id=ANY(%s::uuid[]) ORDER BY r.record_id,m.requirement_id LIMIT 257""",
        (*scope, list(old.keys() | new.keys())),
    ).fetchall()
    for r in related[:256]:
        links.append(("requirement/" + r["requirement_id"], r["kind"] + "/" + r["record_id"]))
    impact, truncated = walk(
        links, {"requirement/" + r for r in diffs}, payload.depth, payload.nodes
    )
    content = {
        "members": rows,
        "removed": removed,
        "base_digest": view["digest"],
        "diffs": diffs,
        "impact": impact,
        "links": [[a, b] for a, b in links if a in impact and b in impact],
        "retest": [n for n in impact if n.startswith(("case/", "cases/", "run/"))],
        "reviewers": profile["policy"]["review_roles"],
        "owner": profile["policy"]["decision_owner"],
        "partial": truncated or view["partial"] or len(related) > 256,
        "proposal": payload.model_dump(mode="json"),
    }
    return {**content, "digest": requirement_drafts.fingerprint(content)}


def decide(db, scope, payload, profile, record_id, *, resolver):
    request = records.read(db, scope, "changes", payload.change)
    if (
        request["digest"] != payload.digest
        or db.execute(
            """SELECT 1 FROM ai_req_records
        WHERE owner_id=%s AND project=%s AND kind='change-decisions'
        AND receipt->>'change'=%s""",
            (*scope, str(payload.change)),
        ).fetchone()
    ):
        raise chat.Conflict
    proposal = Proposal.model_validate(request["proposal"])
    result = payload.model_dump(mode="json")
    rows = request["members"]
    drafts = []
    if payload.outcome == "accept":
        fresh = propose(db, scope, proposal, profile, None, resolver=resolver)
        if fresh["partial"] or fresh["digest"] != payload.digest:
            raise chat.Conflict
        # A removal-only proposal still needs a new reviewable replacement set.
        removal_only = all(d["kind"] == "removed" for d in request["diffs"].values())
        for row in rows:
            if removal_only or row["requirement_id"] in request["diffs"]:
                edit = Edit(
                    expected_revision=row["revision"],
                    wording=row["wording"],
                    profile_revision=payload.profile_revision,
                )
                drafts.append(
                    requirement_drafts.edit(db, scope, row["requirement_id"], edit, profile)
                )
                row["revision"] += 1
        if not drafts:
            raise chat.Conflict
    return {
        **result,
        "removed": request["removed"],
        "drafts": drafts,
        "members": rows,
        "requires_review": bool(drafts),
    }
