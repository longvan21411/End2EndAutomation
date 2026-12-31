"""Advisory impact analysis over a pinned Git comparison and optional baseline."""

from uuid import UUID

from pydantic import Field, model_validator

from ..git import browse, connections, telemetry
from ..storage.chat import Conflict
from . import project_policy as policy
from . import requirement_changes
from . import requirement_traceability as trace
from .project_code import Snapshot
from .project_requirements import Identifier


class Compare(policy.Query):
    base: Snapshot
    head: Snapshot
    baseline: Identifier | None = None
    profile_revision: int | None = Field(default=None, ge=1, le=2147483647)
    depth: int = Field(default=4, ge=1, le=8)
    limit: int = Field(default=100, ge=1, le=100)

    @model_validator(mode="after")
    def valid(self):
        if self.base.repository_id != self.head.repository_id or bool(self.baseline) != bool(
            self.profile_revision
        ):
            raise ValueError
        return self


def rank(data, depth, limit):
    rows = {}
    gaps = []
    if data.get("warning"):
        gaps.append(data["warning"])
    for c in data["changes"]:
        path = c["path"]
        rows[path] = {
            "path": path,
            "before": c.get("old_path"),
            "kind": c["kind"],
            "distance": 0,
            "chain": [path],
        }
        if not path.endswith((".py", ".ts", ".tsx", ".js", ".jsx", ".mjs")):
            gaps.append("Check unsupported or non-source changes manually.")
    for item in data["items"]:
        path = item["path"]
        chain = [e["target"] for e in reversed(item["chain"])] + [path]
        if len(chain) > depth + 1:
            gaps.append("Dependency depth reached.")
        elif path not in rows and len(chain) == len(set(chain)):
            rows[path] = {
                "path": path,
                "kind": "candidate test" if path in data["tests"] else "consumer",
                "distance": len(chain) - 1,
                "chain": chain,
            }
    ordered = sorted(rows.values(), key=lambda r: (r["distance"], r["path"]))
    if len(ordered) > limit:
        gaps.append("Result limit reached.")
    return ordered[:limit], list(dict.fromkeys(gaps))


def related(view, pins, items, depth, limit):
    paths = {p for i in items for p in [i["path"], i["before"] if "before" in i else None] if p}
    roots = set()
    links = []
    for e in view["edges"]:
        if e["stale"] or e["relation"] == "run":
            continue
        a = e["evidence"]
        rid = "requirement/" + e["source"]["requirement_id"]
        links.append((rid, e["endpoint"]))
        if (
            e["relation"] == "commit"
            and a["path"] in paths
            and any(
                (a["repository"], a["revision"]) == (pin["repository_id"], pin["commit"])
                for pin in pins
            )
        ):
            roots.add(rid)
    found, truncated = requirement_changes.walk(links, roots, depth, limit)
    return found, truncated or view["partial"]


def inspect(ctx, q, subject, config, authorize):
    ctx.require("impact.read")
    ctx.require("repository.read")
    rid = q.head.repository_id

    def check():
        row = next(connections.assigned(ctx.db, ctx.agent.id, subject, identifier=UUID(rid)), None)
        if not row:
            raise policy.Denied
        p, adapter, skills = row
        for skill in ("git_diff_analysis", "git_impact_analysis"):
            if (
                skill not in skills
                or skill not in adapter.operations
                or not ctx.agent.can("git", skill)
            ):
                raise policy.Denied
        pins = []
        for snap in (q.base, q.head):
            if snap.ref not in p.refs:
                raise policy.Denied
            sha = adapter.resolve(snap.ref)
            if snap.commit and sha != snap.commit:
                raise Conflict
            pins.append({**snap.model_dump(), "commit": sha})
        return p, pins

    p, pins = check()
    req = browse.Read(
        skill="git_impact_analysis",
        repo=rid,
        ref=q.head.ref,
        base=q.base.ref,
        revision=pins[1]["commit"],
        base_revision=pins[0]["commit"],
        limit=q.limit,
    )
    data = browse.execute(ctx.db, ctx.agent, subject, req, config)
    items, gaps = rank(data, q.depth, q.limit)
    affected = {}
    if q.baseline:
        ctx.require("requirements.read")

        def graph():
            return trace.graph(
                ctx.db,
                (ctx.owner, ctx.agent.id),
                trace.Query(baseline=UUID(q.baseline), profile_revision=q.profile_revision),
                authorize(),
            )

        view = graph()
        affected, partial = related(view, pins, items, q.depth, q.limit)
        if partial or not affected:
            gaps.append("Incomplete or missing baseline links.")
        if graph() != view:
            raise policy.Denied
    if check() != (p, pins):
        raise Conflict
    tests = [r["path"] for r in items if r["kind"] == "candidate test"]
    tests.extend(n for n in affected if n.startswith("case/"))
    return {
        "base": pins[0],
        "head": pins[1],
        "items": items,
        "gaps": gaps,
        "risk": data["risk"],
        "unknown": data["unknown"],
        "components": data["components"],
        "related": affected,
        "candidate_tests": tests[: q.limit],
        "advisory": True,
        "evidence": pins,
    }


def read(ctx, q, subject, config, authorize):
    try:
        with telemetry.capture(1):
            return inspect(ctx, q, subject, config, authorize)
    except browse.Stale:
        raise Conflict from None
    except (connections.Unavailable, browse.Unsupported, browse.Clarify, TimeoutError):
        raise policy.Denied from None
