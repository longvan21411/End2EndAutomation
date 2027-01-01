"""Resolve native links and independently confirmed lifecycle edges on each read."""

from collections import defaultdict, deque
from datetime import UTC, datetime
from typing import Literal

from pydantic import Field

from ..storage import chat, documents, project_edges
from . import project_policy as policy
from . import project_tests
from .project_builds import Label
from .requirement_traceability import Digest


class Query(project_tests.Coverage):
    root: str = Field(default="", max_length=180)
    direction: Literal["forward", "reverse"] = "forward"
    depth: int = Field(ge=1, le=10, default=6)
    limit: int = Field(ge=1, le=256, default=200)


class Pair(policy.Query):
    source: Label
    target: Label


class Decision(policy.Change):
    source: Label
    target: Label
    outcome: Literal["confirm", "withdraw"]
    rationale: str = Field(min_length=1, max_length=300, pattern=r"\S")
    digest: Digest


def endpoints(ctx, resolver, source, target):
    left, right = resolver.resolve(source), resolver.resolve(target)
    kinds = (left["kind"], right["kind"])
    if kinds == ("commit", "build"):
        ctx.require("repository.read")
        if left["revision"] != right["revision"]:
            raise chat.Conflict
    elif kinds in (("build", "release"), ("build", "defect")):
        if (left["build"], left["environment"]) != (right["build"], right["environment"]):
            raise chat.Conflict
    else:
        raise chat.Conflict
    if not all(
        a["current"]
        and ("observed" not in a or datetime.fromisoformat(a["observed"]) <= datetime.now(UTC))
        for a in (left, right)
    ):
        raise chat.Conflict
    return {
        "source": left,
        "target": right,
        "digest": policy.digest([left, right]),
        "expected_revision": project_edges.version(ctx, source, target),
    }


def decide(ctx, q, authorize):
    ctx.require("trace.confirm")

    def check():
        return endpoints(ctx, authorize(), q.source, q.target)

    pair = check()
    if isinstance(q, Pair):
        if check() != pair:
            raise policy.Denied
        return pair
    if pair["digest"] != q.digest or (
        q.intent != "apply" and pair["expected_revision"] != q.expected_revision
    ):
        raise chat.Conflict

    def apply(decision):
        project_edges.save(ctx, q, decision)

    result = ctx.write("trace/decisions", q, apply)
    if check()["digest"] != q.digest:
        raise policy.Denied
    return result


def traverse(edges, q):
    if not q.root:
        return edges[: q.limit], len(edges) > q.limit
    start, end = ("source", "target") if q.direction == "forward" else ("target", "source")
    index = defaultdict(list)
    for edge in edges:
        index[edge[start]].append(edge)
    queue = deque([(q.root, 0)])
    seen = set()
    result = []
    partial = False
    while queue:
        node, d = queue.popleft()
        if node in seen:
            continue
        seen.add(node)
        if d >= q.depth:
            partial |= bool(index[node])
            continue
        for e in index[node]:
            if len(result) == q.limit:
                return result, True
            result.append(e)
            if not e["stale"]:
                queue.append((e[end], d + 1))
    return result, partial


def matrix(view, links, q):
    members = {m["requirement_id"] for m in view["members"]}
    implemented = set()
    design = defaultdict(set)
    passes = defaultdict(set)
    edges = {}

    def add(source, target, stale, pin):
        edges[source, target] = {"source": source, "target": target, "stale": stale, "pin": pin}

    for rid in sorted(members):
        add("goal/" + view["baseline"], "requirement/" + rid, False, view["digest"])
    commits = set()
    for a, b, row in links:
        source = a["kind"] + "/" + a["key"]
        target = b["kind"] + "/" + b["key"]
        add(source, target, False, row)
        if b["kind"] == "build":
            commits.add(source)
    for e in view["edges"]:
        rid = e["source"]["requirement_id"]
        a = e["evidence"]
        source = "requirement/" + rid
        if e["relation"] == "run":
            if a["build"] != q.build or a["environment"] != q.environment:
                continue
            t = datetime.fromisoformat(a["observed"])
            if (q.since and t < datetime.fromisoformat(q.since)) or (
                q.until and t > datetime.fromisoformat(q.until)
            ):
                continue
            source = "case/" + a["case"]
        add(source, e["endpoint"], e["stale"], e["record_id"])
        if e["stale"]:
            continue
        if e["relation"] == "commit" and e["endpoint"] in commits:
            implemented.add(rid)
        if e["relation"] == "case":
            design[rid].add((a["key"], a["digest"]))
        if e["relation"] == "run":
            passes[rid, a["case"], a["case_digest"]].add(a["outcome"])
    verified = {
        rid
        for rid, cases in design.items()
        if all(passes[rid, k, d] == {"passed"} for k, d in cases)
    }
    rows, limited = traverse(list(edges.values()), q)
    gaps = []
    if limited or view["partial"]:
        gaps.append("Incomplete traversal. Baseline totals withheld.")
    counts = None
    if members and not gaps:
        counts = {
            "eligible": len(members),
            "implementation": len(implemented),
            "design": len(design),
            "verified": len(verified),
        }
    if any(r["stale"] for r in rows):
        gaps.append("Stale links excluded from coverage.")
    return {"items": rows, "coverage": counts, "gaps": gaps, "baseline_digest": view["digest"]}


def projection(ctx, q, subject, config, authorize):
    view = project_tests.project(ctx, q, subject, config, authorize)
    resolver = authorize()
    keys = list(resolver.items)
    rows = project_edges.current(ctx, keys)
    view["partial"] |= len(rows) > 512
    links = []
    for row in rows[:512]:
        if row["configuration"] != ctx.agent.configuration_version or row["outcome"] != "confirm":
            continue
        try:
            pair = endpoints(ctx, resolver, row["source_key"], row["target_key"])
        except (documents.MissingDocument, chat.Conflict):
            view["partial"] = True
            continue
        if pair["digest"] != row["pin_digest"]:
            view["partial"] = True
            continue
        a, b = pair["source"], pair["target"]
        if (b["build"], b["environment"]) == (q.build, q.environment):
            links.append((a, b, str(row["decision_id"])))
    result = matrix(view, links, q)
    pins = {r["pin"] for r in result["items"]}
    result["evidence"] = [
        e["evidence"] for e in view["edges"] if e["evidence"] and e["record_id"] in pins
    ]
    for a, b, key in links:
        if key in pins:
            result["evidence"].extend([a, b])
    return result


def read(ctx, q, subject, config, authorize, export):
    ctx.require("trace.read")
    ctx.require("builds.read")
    if not ctx.agent.can("cicd", "pipeline_review"):
        raise policy.Denied
    if not isinstance(q, Query):
        return decide(ctx, q, authorize)
    ctx.require("repository.read")
    if export:
        ctx.require("trace.export")

    def resolve():
        return projection(ctx, q, subject, config, authorize)

    result = resolve()
    if export:
        # JSON only. No server-side download handle or spreadsheet evaluation.
        package = {
            **result,
            "definition": 1,
            "filters": q.model_dump(),
            "generated_at": datetime.now(UTC).isoformat(),
        }
        package["digest"] = policy.digest(package)
        result = {**result, "export": package}
    fresh = resolve()
    if fresh != {k: v for k, v in result.items() if k != "export"}:
        raise policy.Denied
    return result
