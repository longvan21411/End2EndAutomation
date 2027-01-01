"""Compare a reviewed operation to static client and Express evidence. No probes."""

import json
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..git import browse, snapshots, telemetry
from ..git.providers import Unavailable
from ..rag import ingest
from ..storage.chat import Conflict
from ..storage.documents import MissingDocument
from . import api_contract as api
from . import node_analysis, project_code, web_graph, web_profile
from . import project_policy as policy
from .project_architecture import Document
from .system.react_express import CONTRACT

Name = Annotated[str, Field(pattern=r"^[\w.$-]{1,80}$")]
Kind = Literal["string", "number", "boolean", "array", "object", "null"]
Fields = Annotated[
    dict[Annotated[str, Field(pattern=r"^[\w$-]{1,64}\??$")], Kind], Field(max_length=32)
]


class ContractPin(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    document_id: Document
    binding_revision: int = Field(ge=1, le=2147483647)

    def visible(self, ctx):
        doc = ctx.visible().get(self.document_id)
        if not doc or doc["category"] != "api":
            raise policy.Denied
        if doc["revision"] != self.binding_revision:
            raise Conflict
        return doc


class Compare(policy.Query):
    contract: ContractPin
    operation_id: Name
    snapshot: project_code.Snapshot | None = None


class Operation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation_id: Name
    method: Literal["GET", "PUT", "POST", "DELETE", "PATCH", "HEAD", "OPTIONS"]
    route: str = Field(pattern=r"^/[a-zA-Z0-9_./:~{}-]{0,239}$")
    handler: Name | None = None
    authentication: Literal["required", "public", "unknown"] = "unknown"
    request: Fields | None = None
    status: int | None = Field(default=None, ge=100, le=599)
    response: Fields | None = None

    @model_validator(mode="after")
    def valid(self):
        if (
            self.route.startswith("//")
            or ".." in self.route.split("/")
            or not re.fullmatch(api.PATH, self.normalized)
        ):
            raise ValueError
        for fields in (self.request, self.response):
            if fields and len({key.rstrip("?") for key in fields}) != len(fields):
                raise ValueError
        return self

    @property
    def normalized(self):
        return re.sub(r"\{(\w+)\}", r":\1", self.route)


def unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError
    return data


def documented(ctx, q, doc):
    # Read the exact approved original. Text chunks can split an operation across boundaries.
    try:
        path = ingest.original(ctx.options, q.contract.document_id, doc["document_revision"])
        with path.open("rb") as stream:
            raw = stream.read(262145)
        if len(raw) > 262144 or ingest.digest(raw) != doc["digest"]:
            raise Conflict
        rows = json.loads(raw.decode(), object_pairs_hook=unique)
        if isinstance(rows, dict):
            rows = [rows]
        if not isinstance(rows, list) or len(rows) > 100:
            raise ValueError
        ops = [Operation.model_validate(row) for row in rows]
        if len({op.operation_id for op in ops}) != len(ops):
            raise ValueError
    except (ValueError, RecursionError, OSError):
        raise Conflict from None
    for index, op in enumerate(ops):
        if op.operation_id == q.operation_id:
            return op, {
                **q.contract.model_dump(),
                "source": doc["source"],
                "revision": doc["document_revision"],
                "digest": doc["digest"],
                "operation_id": q.operation_id,
                "operation_index": index,
            }
    raise MissingDocument


def shape(value):
    if not isinstance(value, dict):
        return value
    return {k: "object" if isinstance(v, dict) else v for k, v in value.items()}


def differences(fields, actual, side):
    if fields is None or not isinstance(actual, dict):
        return [], [f"{side} schema unresolved"]
    issues = []
    unknown = []
    for name, expected in fields.items():
        key = name.rstrip("?")
        if key not in actual:
            if not name.endswith("?"):
                issues.append(f"{side}.{key} missing")
        elif actual[key] == "unknown":
            unknown.append(f"{side}.{key} type unresolved")
        elif actual[key] != expected:
            issues.append(f"{side}.{key} expected {expected}, found {actual[key]}")
    return issues, unknown


def route_pattern(route):
    # Comparing two declarations requires identical parameter positions.
    # The native client matcher also allows concrete argument values.
    return tuple(":" if part.startswith(":") else part for part in route.strip("/").split("/"))


def candidates(op, report):
    rows = report["mounted_routes"]
    matching = [r for r in rows if route_pattern(op.normalized) == route_pattern(r["route"])]
    exact = [r for r in matching if r["method"] in (op.method, "ALL")]
    if op.handler:
        named = [r for r in rows if r["handlers"] and r["handlers"][-1]["name"] == op.handler]
        if named:
            return [r for r in exact if r in named] or named
    return exact or matching


def compare(op, report, pin):
    items = []
    gaps = list(report["limitations"])
    routes = candidates(op, report)
    if len(routes) != 1:
        gaps.append("Ambiguous mounted handlers." if routes else "No resolved mounted handler.")
    if "unknown_mount" in gaps:
        routes = []
        gaps.append("Mount prefix unresolved.")

    def add(kind, row, fields, issues, unknown):
        where = {**pin, "path": row["path"], "line": row["line_start"], "end": row["line_end"]}
        items.append(
            {
                "kind": kind,
                "location": where,
                "fields": fields,
                "differences": issues,
                "unknown": unknown,
            }
        )
        gaps.extend(unknown)

    if len(routes) == 1:
        route = routes[0]
        problems = []
        unknown = []
        if route["method"] not in (op.method, "ALL"):
            problems.append("Handler method differs")
        if route_pattern(op.normalized) != route_pattern(route["route"]):
            problems.append("Mounted route differs")
        handlers = route["handlers"]
        auth = any(h["kind"] == "authorization_candidate" for h in handlers)
        if op.authentication == "public" and auth:
            unknown.append("Possible authorization middleware on documented public route")
        if op.authentication == "required" and not auth:
            unknown.append("Required authentication not established by static evidence")
        if op.handler and (not handlers or handlers[-1]["name"] != op.handler):
            unknown.append("Documented handler name unresolved")
        add(
            "handler",
            route,
            {
                "method": route["method"],
                "route": route["route"],
                "authentication": "middleware candidate" if auth else "unknown",
                "handler": handlers[-1]["name"] if handlers else None,
                "body_reads": sorted({k["key"] for k in route["body_keys"] if k["key"]})[:32],
            },
            problems,
            unknown,
        )
        if handlers and handlers[-1].get("definition"):
            add("definition", handlers[-1]["definition"], {"name": handlers[-1]["name"]}, [], [])
        for access in route["body_keys"][:8]:
            add("request read", access, {"key": access["key"]}, [], [])
        if len(route["body_keys"]) > 8 or len(route["mounts"]) > 8:
            gaps.append("Showing up to eight body reads and eight mounts.")
        for mount in route["mounts"][:8]:
            add("mount", mount, {"prefix": mount["prefix"]}, [], [])
        responses = route.get("responses", [])
        if not responses:
            gaps.append("Response unresolved")
        if len(responses) > 12:
            gaps.append("Response limit reached")
        for response in responses[:12]:
            status = response["status"]
            actual = shape(response["shape"])
            issues, unknown = [], []
            if status is None or op.status is None:
                unknown.append("Response status unresolved")
            elif status != op.status:
                if all(r["status"] != op.status for r in responses):
                    issues.append(f"Expected status {op.status}, found {status}")
                else:
                    unknown.append("Additional response branch")
            if "redirect" in response:
                unknown.append("Redirect not followed")
            elif status == op.status or op.status is None:
                missing, uncertain = differences(op.response, actual, "response")
                issues.extend(missing)
                unknown.extend(uncertain)
            add(
                "response",
                response,
                {"status": status, "shape": actual, "redirect": "redirect" in response},
                issues,
                unknown,
            )
    callers = [
        t
        for t in report["traces"]
        if t["boundary"] == "local"
        and t["url"]
        and (
            api.matches(t["url"], op.normalized)
            or (len(routes) == 1 and api.matches(t["url"], routes[0]["route"]))
        )
    ]
    # A different verb at the same URL may have its own mounted handler.
    # Only flag a mismatch when it cannot be attributed to that other operation.
    callers = [
        t
        for t in callers
        if t["method"] == op.method
        or not any(
            r["method"] == t["method"] and api.matches(t["url"], r["route"]) and r not in routes
            for r in report["mounted_routes"]
        )
    ]
    if not callers:
        gaps.append("Caller unresolved")
    if len(callers) > 12:
        gaps.append("Caller limit reached")
    for trace in callers[:12]:
        actual = shape(trace["payload"])
        issues, unknown = differences(op.request, actual, "request")
        if not trace["method"]:
            unknown.append("Dynamic request method")
        elif trace["method"] != op.method:
            issues.append("Caller method differs")
        if not api.matches(trace["url"], op.normalized):
            issues.append("Caller route differs")
        add(
            "caller",
            trace,
            {"method": trace["method"], "request": actual, "transport": trace["transport"]},
            issues,
            unknown,
        )
    return items, list(dict.fromkeys(gaps))


def inspect(ctx, q, subject, config, op):
    if (
        not q.snapshot
        or "repository.read" not in ctx.actions
        or not ctx.agent.can("react_express", node_analysis.ROUTES)
    ):
        return None
    request = web_profile.ProfileRequest(
        repo=q.snapshot.repository_id, ref=q.snapshot.ref, revision=q.snapshot.commit or ""
    )
    try:
        with telemetry.capture(1):
            snap = snapshots.Snapshot(ctx.db, ctx.owner, subject, ctx.agent, request, config)
            if "source" not in snap.policy.options:
                return None
            report = web_graph.build(snap, CONTRACT, include_routes=True)
            pin = {**q.snapshot.model_dump(), "commit": snap.sha}
            items, gaps = compare(op, report, pin)
            snap.check()
            return pin, items, gaps
    except browse.Stale:
        raise Conflict from None
    except (Unavailable, TimeoutError):
        return None


def read(ctx, q, subject, config):
    ctx.require("interfaces.read")
    ctx.require("sources.search")
    if not ctx.agent.can("react_express", CONTRACT) or not ctx.agent.can("research", "knowledge"):
        raise policy.Denied
    doc = q.contract.visible(ctx)
    op, locator = documented(ctx, q, doc)
    analysis = inspect(ctx, q, subject, config, op)
    if q.contract.visible(ctx) != doc:
        raise Conflict
    pin, items, gaps = analysis or (
        None,
        [],
        ["Documentation only. No authorized source comparison available."],
    )
    conflict = any(item["differences"] for item in items)
    if conflict:
        gaps.append("Static differences require review.")
    if op.authentication == "unknown":
        gaps.append("Authentication unspecified")
    match = "partial" if gaps else "static_match"
    if conflict:
        match = "conflict"
    if not pin:
        match = "documentation_only"
    return {
        "documented": op.model_dump(),
        "contract": locator,
        "snapshot": pin,
        "items": items,
        "runtime_observed": False,
        "match": match,
        "evidence": [locator, *[i["location"] for i in items]],
        "gaps": gaps,
    }
