"""Read-only endpoint review. Never run a build or publish a comment here."""

import re
from pathlib import PurePosixPath
from statistics import median
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from ..git import browse, comparison, javascript, parser
from ..git.js_ast import descend
from ..git.providers import Unavailable
from ..git.snapshots import Snapshot
from ..runner.browser import SHA, Strict
from . import web_graph
from .web_profile import TEST

UNITS = {
    "renders": "count",
    "bundle": "bytes",
    "waterfall": "ms",
    "event_loop": "ms",
    "memory": "bytes",
    "queries": "count",
}
Sample = Annotated[float, Field(strict=True, ge=0, le=1e15, allow_inf_nan=False)]


class Series(Strict):
    revision: SHA
    environment: Annotated[str, Field(pattern="^[a-f0-9]{64}$")]
    values: list[Sample] = Field(min_length=3, max_length=100)


class Metric(Strict):
    name: Literal["renders", "bundle", "waterfall", "event_loop", "memory", "queries"]
    baseline: Series
    current: Series


class Request(Strict):
    repo: UUID
    ref: str = Field(default="", max_length=240)
    revision: SHA
    base: str = Field(min_length=1, max_length=240)
    base_revision: SHA
    metrics: list[Metric] = Field(default_factory=list, max_length=6)

    @property
    def evidence(self):
        return (browse.Read(skill="git_diff_analysis"),)


def measure(request):
    result = {}
    for metric in request.metrics:
        a, b = metric.baseline, metric.current
        if (
            (a.revision, b.revision) != (request.base_revision, request.revision)
            or a.environment != b.environment
            or len(a.values) != len(b.values)
            or metric.name in result
        ):
            raise Unavailable
        base, current = median(a.values), median(b.values)
        noisy = any(max(v) - min(v) > median(v) * 0.2 for v in (a.values, b.values))
        result[metric.name] = {
            "source": "caller_supplied",
            "environment": a.environment,
            "unit": UNITS[metric.name],
            "samples": len(a.values),
            "baseline": base,
            "current": current,
            "tolerance": 0.1,
            "outcome": "inconclusive"
            if noisy
            else "regression"
            if current > base * 1.1
            else "improvement"
            if current < base * 0.9
            else "stable",
        }
    return result


RULES = {
    "unchecked_reply": (
        "high",
        "Check that reply is a string before trimming. Return an empty string for missing replies.",
    ),
    "unsafe_assertion": ("medium", "Narrow nullable values before property access."),
    "silent_failure": ("high", "Report the failure and restore a usable UI state."),
    "missing_alt": (
        "medium",
        "Provide alternative text or mark a decorative image with empty alt.",
    ),
    "server_import": ("high", "Move Node filesystem access behind a server API."),
    "legacy_render": (
        "medium",
        "Check react-dom compatibility and migrate to createRoot for React 19.",
    ),
    "blocking_io": ("medium", "Measure event-loop delay and use asynchronous file access."),
    "effect_loop": ("high", "Supply stable dependencies or derive the value during render."),
}
REPLY = re.compile(rb"([A-Za-z_]\w*)\.reply\.trim\(\)")


def rules(node, path):
    kind = node.type
    if kind == "call_expression":
        if match := REPLY.fullmatch(node.text):
            parent = node.parent
            guarded = (
                parent.type == "ternary_expression"
                and parent.child_by_field_name("consequence") == node
                and parent.child_by_field_name("condition").text
                in (
                    b"typeof " + match[1] + b'.reply === "string"',
                    b"typeof " + match[1] + b".reply === 'string'",
                )
            )
            if not guarded:
                yield "unchecked_reply"
        if node.text.startswith((b"fs.readFileSync(", b"readFileSync(", b"fs.writeFileSync(")):
            yield "blocking_io"
        if node.text.startswith(b"ReactDOM.render("):
            yield "legacy_render"
        if re.fullmatch(rb"useEffect\(\s*\(\)\s*=>\s*set[A-Z]\w*\([^()]*\)\s*\)", node.text):
            yield "effect_loop"
    elif kind == "non_null_expression":
        yield "unsafe_assertion"
    elif kind == "catch_clause" and node.child_by_field_name("body").named_child_count == 0:
        yield "silent_failure"
    elif (
        kind in ("jsx_opening_element", "jsx_self_closing_element")
        and re.match(rb"<img\b", node.text)
        and not re.search(rb"\balt\s*=|\.\.\.", node.text)
    ):
        yield "missing_alt"
    elif (
        kind == "import_statement"
        and path.endswith(("tsx", "jsx"))
        and re.search(rb"""['"](?:node:)?fs(?:/promises)?['"]""", node.text)
    ):
        yield "server_import"


def scan(path, raw, lines, skill, deadline):
    parsed = javascript.inspect(path, raw, deadline, details=True, include_tree=True)
    if "error" in parsed:
        raise ValueError
    for node in descend(parsed["tree"]):
        line = node.start_point.row + 1
        if lines is not None and line not in lines:
            continue
        for rule in rules(node, path):
            if skill == "architecture_review" and rule not in ("server_import", "legacy_render"):
                continue
            if skill == "react_performance" and rule not in ("blocking_io", "effect_loop"):
                continue
            severity, fix = RULES[rule]
            yield {
                "rule": rule,
                "path": path,
                "line": line,
                "end_line": node.end_point.row + 1,
                "byte_start": node.start_byte,
                "byte_end": node.end_byte,
                "severity": severity,
                "confidence": "medium",
                "remediation": fix,
                "kind": "static_hypothesis",
            }


def review(db, owner, subject, agent, request, config, skill):
    if (
        not agent.can("react_express", skill)
        or request.metrics
        and not agent.can("react_express", "react_performance")
    ):
        raise Unavailable
    s = Snapshot(db, owner, subject, agent, request, config)
    if "source" not in s.policy.options or request.base not in s.policy.refs:
        raise Unavailable
    if s.adapter.resolve(request.base) != request.base_revision:
        raise browse.Stale
    metrics = measure(request)
    query = browse.Read(
        skill="git_diff_analysis",
        ref=s.ref,
        base=request.base,
        base_revision=request.base_revision,
        limit=40,
    )
    diff = comparison.compare(
        db,
        s.adapter,
        s.policy,
        query,
        s.sha,
        authorize=lambda: s.authorize(agent)[0],
        config=config,
    )
    graph = web_graph.build(s, "dependency_analysis")
    limits = set(graph["limitations"])
    if diff["incomplete"]:
        limits.add("partial_diff")
    changed = {}
    impact = {}
    callers = set()
    for item in diff["items"]:
        path = item["path"]
        if PurePosixPath(path).suffix.lower() not in parser.WEB:
            continue
        if item["kind"] == "deleted":
            limits.add("deleted_source")
            continue
        changed[path] = {
            i
            for h in item.get("hunks", [])
            for i in range(h["new_start"], h["new_start"] + h["new_count"])
        }
        impact[path] = [r["path"] for r in graph["consumers"].get(path, [])]
        callers.update(impact[path])
    findings = {}
    for path in [*changed, *sorted(callers - changed.keys())]:
        if path not in graph["files"]:
            limits.add("missing_file")
            continue
        try:
            raw = browse.file_text(s.adapter, s.policy, s.sha, path).encode()
            for f in scan(path, raw, changed.get(path), skill, s.adapter.deadline):
                if len(findings) >= 200:
                    limits.add("finding_limit")
                    break
                f["scope"] = "changed" if path in changed else "caller"
                findings[path, f["rule"], f["byte_start"], f["byte_end"]] = f
        except (ValueError, Unavailable):
            limits.add("unreadable_or_invalid")
    s.check()
    if s.adapter.resolve(request.base) != request.base_revision:
        raise browse.Stale
    return {
        "revision": s.sha,
        "base_revision": request.base_revision,
        "comparison": diff["snapshot"],
        "impact": impact,
        "affected_tests": sorted(p for p in callers | changed.keys() if TEST.search(p)),
        "findings": sorted(
            findings.values(),
            key=lambda x: (
                x["severity"],
                x["scope"] != "changed",
                x["rule"] != "unchecked_reply",
                x["path"],
                x["line"],
            ),
        ),
        "measurements": metrics,
        "limitations": sorted(limits),
        "partial": bool(limits),
    }
