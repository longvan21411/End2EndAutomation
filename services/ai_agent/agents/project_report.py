"""Versioned, personal project activity. No prompt, excerpt or model name leaves storage."""

import re
from collections import Counter, defaultdict
from datetime import date, timedelta
from math import ceil
from typing import Literal

from pydantic import Field, model_validator

from ..storage import project_reports
from ..storage.chat import Conflict
from . import project_policy as policy
from .project_builds import Digest


class Query(policy.Query):
    start: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    end: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    profile_revision: int | None = Field(default=None, ge=1, le=2147483647)
    build: Digest | None = None
    metric_version: Literal["cfw-v1"]

    @model_validator(mode="after")
    def window(self):
        if (
            not timedelta(0)
            < date.fromisoformat(self.end) - date.fromisoformat(self.start)
            <= timedelta(days=93)
        ):
            raise ValueError
        return self


class Export(Query):
    snapshot: str = Field(pattern=r"^[0-9a-f]{64}$")


def usage(rows):
    ledger = {r["id"]: r for r in rows if r["kind"] == "usage" and r["usage_source"] != "step"}
    calls = [r for r in ledger.values() if r["usage_source"] in ("provider", "local")]
    measured = [r["total_tokens"] for r in ledger.values() if r["total_tokens"] is not None]
    # Plans v1 reserve zero model calls. Missing usage on chat activity stays unknown.
    plan_only = bool(rows) and all(r["kind"] == "attempt" for r in rows)
    return {
        "records": len(ledger),
        "calls": len(calls),
        "missing": len(ledger) - len(measured),
        "known_tokens": sum(measured) if measured else 0 if plan_only else None,
        "historical": len(ledger) - len(calls),
        "providers": dict(Counter(r["provider"] for r in calls)),
        "cost": None,
    }


OUTCOMES = {
    "complete",
    "failed",
    "unavailable",
    "denied",
    "cancelled",
    "abandoned",
    "running",
    "timed_out",
    "stale",
}


def outcome(status):
    return status if status in OUTCOMES else "other"


def metrics(rows):
    traces = {r["request_id"]: r for r in rows if r["kind"] in ("trace", "attempt")}
    durations = sorted(t["duration_ms"] for t in traces.values() if t["duration_ms"] is not None)
    tasks = [r for r in rows if r["kind"] == "attempt"]
    flows = [r for r in rows if r["kind"] == "workflow"]
    completed = sum(r["status"] == "completed" for r in flows)
    return {
        "workflows": len(flows),
        "completed": completed,
        "completion_rate": completed / len(flows) if flows else None,
        "failed_calls": sum(
            r["kind"] == "usage"
            and r["usage_source"] in ("provider", "local")
            and r.get("status") == "error"
            for r in rows
        ),
        "events": sum(r["kind"] == "event" for r in rows),
        "tasks": len({r["id"] for r in tasks}),
        "attempts": len(tasks),
        "retries": sum(r["attempt"] > 1 for r in tasks),
        "outcomes": dict(Counter(outcome(r["status"]) for r in tasks)),
        "requests": len(traces),
        "timed_requests": len(durations),
        "p95_ms": durations[ceil(len(durations) * 0.95) - 1] if durations else None,
        "usage": usage(rows),
    }


def report(ctx, q, authorize):
    ctx.require("reports.read")
    export = isinstance(q, Export)
    if export:
        ctx.require("reports.export")
    include_quality = q.profile_revision is not None and not q.build
    if include_quality:
        grant = authorize()
    facts = project_reports.facts(ctx, q)
    quality = project_reports.quality(ctx, q) if include_quality else None
    rows = [r for r in facts if r["created_at"] is not None]
    days = defaultdict(list)
    for r in rows:
        days[r["created_at"].date().isoformat()].append(r)
    totals = metrics(rows)
    gaps = []
    if not rows and not (quality and quality["checks"]):
        gaps.append("No attributable activity in this window.")
    if len(facts) != len(rows):
        gaps.append("Some attempts have no retained trace and cannot be dated.")
    if totals["requests"] > totals["timed_requests"]:
        gaps.append("Some requests have no timing.")
    if totals["usage"]["missing"]:
        gaps.append("Token measurements are incomplete.")
    if quality and quality["incomplete"]:
        gaps.append("Some requirement checks had evidence gaps.")
    if q.build:
        gaps.append("Only plan attempts have a verified build input. Chat is excluded.")
    filters = q.model_dump(exclude={"snapshot"})
    data = {
        "filters": filters,
        "totals": totals,
        "quality": quality,
        "missing_attempt_times": len(facts) - len(rows),
        "items": [{"day": day, **metrics(batch)} for day, batch in days.items()],
        "definitions": {
            "window": "UTC start inclusive, end exclusive. Each record uses its own timestamp.",
            "p95_ms": "Nearest rank over distinct retained timed requests, including retries.",
            "usage": "Original usage IDs, excluding step markers. Historical tokens are not calls.",
            "cost": "Unknown without an approved rate card.",
        },
    }
    snapshot = policy.digest(
        [
            str(ctx.owner),
            ctx.agent.id,
            ctx.revision,
            data,
            gaps,
            [[str(value) for value in r.values()] for r in facts],
        ]
    )
    if include_quality and (grant != authorize() or quality != project_reports.quality(ctx, q)):
        raise policy.Denied
    if export:
        if q.snapshot != snapshot or facts != project_reports.facts(ctx, q):
            raise Conflict
        return {**data, "gaps": gaps}
    links = {}
    for r in rows:
        rid = r["request_id"]
        if rid and re.fullmatch(r"req-[0-9a-f]{16}", rid):
            links[rid] = {
                "request": rid,
                "workflow": str(r["workflow_id"]) if r["workflow_id"] else None,
                "duration_ms": r["duration_ms"],
            }
    return {
        **data,
        "snapshot": snapshot,
        "gaps": gaps,
        "links": sorted(links.values(), key=lambda r: r["duration_ms"] or 0, reverse=True)[:25],
    }
