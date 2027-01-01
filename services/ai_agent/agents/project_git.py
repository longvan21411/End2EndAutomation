"""Project read adapter over the native Git permission and snapshot boundary."""

from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator

from ..git import browse, connections, policy, providers, search, telemetry
from ..storage.chat import Conflict
from . import project_policy

SKILLS = {
    "file": "git_file_read",
    "history": "git_commit_history",
    "compare": "git_diff_analysis",
    "symbol": "git_symbol_search",
}
Sha = Annotated[str, Field(pattern="^[0-9a-f]{40}$")]


class Evidence(project_policy.Query):
    repository_id: str = Field(pattern=r"^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$")
    operation: Literal["file", "history", "compare", "symbol"]
    ref: str
    path: str
    base: str | None = None
    commit: Sha | None = None
    base_commit: Sha | None = None
    start: int = Field(default=1, ge=1, le=262144)
    limit: int = Field(default=20, ge=1, le=100)
    query: str = Field(default="", max_length=160)

    @model_validator(mode="after")
    def valid(self):
        if (
            not providers.valid_path(self.path)
            or not providers.valid_ref(self.ref)
            or (self.base is not None and not providers.valid_ref(self.base))
            or (self.operation == "compare") != (self.base is not None)
            or (self.operation == "symbol") != bool(self.query.strip())
            or (self.start != 1 and self.operation != "file")
            or (self.base_commit and not self.base)
            or policy.SECRET.search(self.query)
        ):
            raise ValueError
        return self


def authorized(ctx, subject, q):
    skill = SKILLS[q.operation]
    if not ctx.agent.can("git", skill):
        raise project_policy.Denied
    row = next(
        connections.assigned(ctx.db, ctx.agent.id, subject, identifier=UUID(q.repository_id)), None
    )
    if not row:
        raise project_policy.Denied
    p, adapter, grants = row
    if (
        skill not in grants
        or skill not in adapter.operations
        or q.ref not in p.refs
        or (q.base and q.base not in p.refs)
        or not policy.permits(p, q.path)
        or (q.operation in {"compare", "history"} and "history" not in p.options)
    ):
        raise project_policy.Denied
    return p, adapter


def resolve(ctx, subject, q):
    p, adapter = authorized(ctx, subject, q)
    head = adapter.resolve(q.ref)
    base = adapter.resolve(q.base) if q.base else None
    if (q.commit and q.commit != head) or (q.base_commit and q.base_commit != base):
        raise Conflict
    if q.operation == "history":
        parent = q.path.rpartition("/")[0]
        if not any(
            path == q.path and not directory for path, directory in adapter.tree(head, parent)
        ):
            raise project_policy.Denied
    return p, head, base


def project(q, data, head, base):
    # No author, arbitrary commit message, patch or full symbol body leaves the native reader.
    if q.operation == "file":
        return [
            {k: data[k] for k in ("line_start", "line_end", "text")}
            | {
                "path": q.path,
                "commit": head,
                "excerpt_sha256": sha256(data["text"].encode()).hexdigest(),
            }
        ]
    if q.operation == "history":
        return [
            {"change_id": row["sha"], "committed_at": row["committed_at"]} for row in data["items"]
        ]
    if q.operation == "symbol":
        return [
            {k: row[k] for k in ("path", "line_start", "line_end", "definitions")}
            | {"commit": head}
            for row in data["items"]
        ]
    items = []
    for change in data["items"][: q.limit]:
        item = {"kind": change["kind"]}
        if change.get("old_path"):
            item["before"] = {"path": change["old_path"], "commit": base}
        if change["kind"] != "deleted":
            item["after"] = {"path": change["path"], "commit": head}
        item["ranges"] = [
            {k: h[k] for k in ("old_start", "old_count", "new_start", "new_count")}
            for h in change.get("hunks", [])
        ][:50]
        items.append(item)
    return items


def read(ctx, q, subject, config):
    ctx.require("repository.read")
    try:
        with telemetry.capture(1):
            p, head, base = resolve(ctx, subject, q)
            request = browse.Read(
                repo=q.repository_id,
                ref=q.ref,
                path=q.path,
                revision=head,
                skill=SKILLS[q.operation],
                start=q.start,
                limit=q.limit,
                query=q.query,
                base=q.base or "",
                base_revision=base or "",
            )
            data = browse.execute(ctx.db, ctx.agent, subject, request, config)
            if data["revision"] != head or data.get("base_revision") != base:
                raise Conflict
            items = project(q, data, head, base)
            try:
                search.generation(ctx.db, p, q.ref, head)
                freshness = "current"
            except browse.Stale:
                if q.operation == "symbol":
                    raise Conflict from None
                freshness = "missing or stale"
            if resolve(ctx, subject, q) != (p, head, base):
                raise Conflict
    except browse.Stale:
        raise Conflict from None
    except (connections.Unavailable, browse.Unsupported, browse.Clarify):
        raise project_policy.Denied from None
    gaps = []
    if (
        data.get("incomplete")
        or data.get("warning")
        or data.get("next_offset") is not None
        or data.get("truncated")
    ):
        gaps.append("Partial view. Inspect the native Git result for details.")
    if not items:
        gaps.append("No verified matches in the selected range.")
    pin = {
        "repository_id": q.repository_id,
        "ref": q.ref,
        "commit": head,
        "connection_revision": p.revision,
        "operation": q.operation,
    }
    if q.operation != "compare":
        pin["path"] = q.path
    else:
        pin.update(base=q.base, base_commit=base)
    return {
        **pin,
        "items": items,
        "index": freshness,
        "gaps": gaps,
        "evidence": [{**pin, **{k: v for k, v in row.items() if k != "text"}} for row in items],
    }
