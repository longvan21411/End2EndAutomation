"""Revision-bound definitions, static import paths and independently reviewed design."""

from contextlib import contextmanager
from hashlib import sha256
from pathlib import PurePosixPath
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..git import browse, connections, impact, parser, providers, search, telemetry
from ..git.policy import permits
from ..storage.chat import Conflict
from . import project_architecture as architecture
from . import project_policy as policy
from .project_git import Sha


class Snapshot(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    repository_id: architecture.Document
    ref: str
    commit: Sha | None = None

    @model_validator(mode="after")
    def validate_ref(self):
        if not providers.valid_ref(self.ref):
            raise ValueError
        return self


class Explain(policy.Query):
    snapshot: Snapshot
    symbol: str = Field(default="", max_length=160, pattern=r"^[\w.$]*$")
    path: str = ""
    line: int | None = Field(default=None, ge=1, le=262144)
    depth: int = Field(default=2, ge=1, le=4)
    component: architecture.Identifier | None = None

    @model_validator(mode="after")
    def selection(self):
        if (
            (not self.symbol and not self.path)
            or (self.path and not providers.valid_path(self.path))
            or (self.line and (not self.path or not self.snapshot.commit))
        ):
            raise ValueError
        return self


@contextmanager
def indexed(ctx, subject, snapshot, skills):
    """Revalidate the connection, native skills, ref and index generation at delivery."""
    ctx.require("repository.read")

    def resolve():
        row = next(
            connections.assigned(
                ctx.db, ctx.agent.id, subject, identifier=UUID(snapshot.repository_id)
            ),
            None,
        )
        if not row:
            raise policy.Denied
        p, adapter, grants = row
        if snapshot.ref not in p.refs or any(
            skill not in grants
            or skill not in adapter.operations
            or not ctx.agent.can("git", skill)
            for skill in skills
        ):
            raise policy.Denied
        head = adapter.resolve(snapshot.ref)
        if snapshot.commit and snapshot.commit != head:
            raise Conflict
        return p, adapter, head, search.generation(ctx.db, p, snapshot.ref, head)

    try:
        with telemetry.capture(1):
            p, adapter, head, job = resolve()
            yield p, adapter, head, job, resolve
            fresh, _, commit, generation = resolve()
            if (fresh, commit, generation) != (p, head, job):
                raise Conflict
    except search.Stale:
        raise Conflict from None
    except (connections.Unavailable, UnicodeError, TimeoutError):
        raise policy.Denied from None


def definitions(db, p, adapter, job, head, q):
    if q.path and not permits(p, q.path):
        raise policy.Denied
    rows = db.execute(
        """SELECT path,content_hash,name,kind,line_start,line_end
        FROM ai_git_files JOIN ai_git_symbols USING(file_id)
        WHERE job_id=%s AND (%s='' OR path=%s)
        AND (%s='' OR name=%s OR split_part(name,'.',-1)=%s)
        AND (%s=0 OR line_start=%s) ORDER BY path,line_start,name LIMIT 26""",
        (job, q.path, q.path, q.symbol, q.symbol, q.symbol, q.line or 0, q.line or 0),
    ).fetchall()
    files = {}
    for row in rows[:25]:
        path = row["path"]
        if path not in files:
            raw = browse.file_text(adapter, p, head, path).encode()
            if sha256(raw).hexdigest() != row["content_hash"]:
                raise Conflict
            parsed, _ = parser.parse(path, raw)
            if not parsed:
                raise Conflict
            files[path] = parsed["symbols"]
        if tuple(row[k] for k in ("name", "kind", "line_start", "line_end")) not in files[path]:
            raise Conflict
    return rows


def calls(path, body, name, definition=None, observations=None):
    """Report syntax matches only. Binding and dispatch may differ at runtime."""
    if observations is None:
        observations = []
    grammar = parser.GRAMMARS.get(PurePosixPath(path).suffix.lower())
    if not grammar:
        return []
    root = parser.syntax_tree(body.encode(), grammar[1])
    if root.has_error:
        return []
    stack = [root]
    lines = []
    for _ in range(30000):
        if not stack or len(lines) >= 10:
            break
        node = stack.pop()
        stack.extend(reversed(node.named_children))
        line = node.start_point.row + 1
        within = definition and definition["line_start"] <= line <= definition["line_end"]
        if (
            within
            and len(observations) < 12
            and node.type
            in (
                "return_statement",
                "raise_statement",
                "throw_statement",
                "if_statement",
                "await_expression",
                "await",
            )
        ):
            observations.append(f"Line {line} contains {node.type.split('_')[0]} syntax.")
        if node.type in ("call", "call_expression", "invocation_expression"):
            fun = node.child_by_field_name("function")
            if within and len(observations) < 12:
                if (
                    fun
                    and fun.type
                    in ("identifier", "attribute", "member_expression", "member_access_expression")
                    and len(fun.text) <= 100
                    and all(part.isidentifier() for part in fun.text.decode().split("."))
                ):
                    observations.append(f"Line {line} contains a call to {fun.text.decode()}.")
                else:
                    observations.append(f"Line {line} contains a call with unresolved target.")
            if fun and fun.text.decode().split(".")[-1] == name:
                lines.append(node.start_point.row + 1)
    return lines


def explain(ctx, q, subject):
    ctx.require("code.read")
    snap = q.snapshot
    skills = ("git_symbol_search", "git_dependency_analysis", "git_file_read")
    with indexed(ctx, subject, snap, skills) as (p, adapter, head, job, resolve):
        rows = definitions(ctx.db, p, adapter, job, head, q)
        pin = {
            **snap.model_dump(),
            "commit": head,
            "parser": parser.VERSION,
            "connection_revision": p.revision,
        }
        gaps = []
        items = rows[:25]
        evidence = [{**pin, **row} for row in items]
        result = {
            "items": items,
            "snapshot": {**snap.model_dump(), "commit": head},
            "parser": parser.VERSION,
            "connection_revision": p.revision,
            "gaps": gaps,
            "evidence": evidence,
            "depth": q.depth,
            "limits": {"definitions": 25, "consumers": 20, "call_files": 10, "calls_per_file": 10},
            "observations": [],
            "consumers": [],
            "dependencies": [],
            "callers": [],
        }
        if not rows:
            gaps.append(
                "No indexed definition. Check for a deleted, generated or unsupported file."
            )
            return result
        if len(rows) > 1:
            gaps.append("Ambiguous selection. Choose a definition by path and line.")
            if len(rows) > 25:
                gaps.append("First 25 definitions only. Narrow the selection.")
            return result
        row = rows[0]
        if row["path"].endswith((".ts", ".tsx", ".mts", ".cts")):
            gaps.append("TypeScript signature-only overloads may be absent from this index.")
        path = row["path"]
        result["observations"].append(f"{path} declares {row['name']} ({row['kind']}).")
        data = impact.analyze(
            ctx.db,
            adapter,
            p,
            browse.Read(skill=skills[1], ref=snap.ref, path=path),
            head,
            authorize=lambda: resolve()[0],
            config=None,
        )
        if data["warning"]:
            gaps.append(data["warning"])
        consumers = [r for r in data["items"] if len(r["chain"]) <= q.depth]
        if len(data["items"]) > len(consumers) or len(consumers) > 20:
            gaps.append("Consumer traversal bounded by depth and 20 results.")
        result["consumers"] = consumers[:20]
        result["dependencies"] = data["dependencies"]
        for edge in [*result["dependencies"], *(e for c in consumers[:20] for e in c["chain"])]:
            evidence.append({**pin, **edge})
        candidates = [path] + [r["path"] for r in consumers if len(r["chain"]) == 1]
        if len(candidates) > 10:
            gaps.append("Call search limited to ten files.")
        for source in candidates[:10]:
            body = browse.file_text(adapter, p, head, source)
            for line in calls(
                source,
                body,
                row["name"].split(".")[-1],
                row if source == path else None,
                result["observations"],
            ):
                match = {"path": source, "line": line}
                result["callers"].append(match)
                evidence.append({**pin, **match})
        if any("unresolved target" in message for message in result["observations"]):
            gaps.append("Dynamic call targets require runtime evidence.")
        result["observations"].append(
            "Imports link files. Call names are candidates. Runtime dispatch is unverified."
        )
        if q.component:
            graph = architecture.dispatch(
                ctx,
                "components/" + q.component,
                architecture.Lookup(configuration_version=q.configuration_version, depth="0"),
            )
            node = next(n for n in graph["items"] if n["id"] == q.component)
            result["design"] = {
                **node,
                "revision": graph["revision"],
                "document_id": graph["document_id"],
            }
            evidence.extend(graph["evidence"])
            gaps.extend(graph["gaps"])
            if row["name"] not in node["interfaces"]:
                gaps.append(
                    "Definition absent from declared interfaces. Component link unverified."
                )
            else:
                result["observations"].append(
                    "Name matches a declared interface. Verify implementation separately."
                )
        return result
