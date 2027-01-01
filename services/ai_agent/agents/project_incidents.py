"""Read-only incident timelines from reviewed records and scoped request traces."""

from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from ..storage.chat import Conflict
from . import project_builds as builds
from . import project_policy as policy


class Event(builds.Record):
    id: builds.Label
    observed_at: AwareDatetime
    kind: Literal["failure", "healthy", "dependency_failure", "test_failed", "test_passed", "gap"]
    service: builds.Label


class Incident(builds.Record):
    incident_id: builds.Label
    build: builds.Digest
    environment: builds.Label
    run_id: builds.Label
    requests: list[builds.Label] = Field(max_length=50)
    events: list[Event] = Field(max_length=100)
    clock_skew_seconds: int = Field(ge=0, le=3600)


class Analyze(policy.Query):
    incident: builds.Pin
    pipeline: builds.Pin
    snapshot: builds.Snapshot
    build: builds.Digest
    since: str = Field(max_length=40)
    until: str = Field(max_length=40)

    @model_validator(mode="after")
    def valid(self):
        start, end = self.window()
        if not timedelta(0) < end - start <= timedelta(days=7):
            raise ValueError
        return self

    def window(self):
        start, end = map(datetime.fromisoformat, (self.since, self.until))
        if not start.tzinfo or not end.tzinfo:
            raise ValueError
        return start, end


def traces(ctx, ids):
    return ctx.db.execute(
        """SELECT t.request_id,t.workflow_id,t.status_code,t.created_at
    FROM ai_request_traces t JOIN ai_sessions s USING(session_id,owner_id)
    WHERE t.owner_id=%s AND s.agent_id=%s AND t.request_id=ANY(%s)
    ORDER BY t.request_id""",
        (ctx.owner, ctx.agent.id, ids),
    ).fetchall()


def timeline(data, deploy, rows, start, end):
    events = {}
    gaps = []

    def add(key, at, kind, **details):
        entry = {"id": key, "time": at.astimezone(UTC).isoformat(), "kind": kind, **details}
        if key in events and events[key] != entry:
            raise Conflict
        if start <= at <= end:
            events[key] = entry

    when = None
    if deploy and deploy["status"] == "passed":
        when = datetime.fromisoformat(deploy["observed_at"])
        add("deployment", when, "deployment", artifact=deploy["artifact"])
    else:
        gaps.append("Deployment time unconfirmed.")
    for e in data.events:
        add("event/" + e.id, e.observed_at, e.kind, service=e.service)
    for row in rows:
        status = row["status_code"]
        kind = (
            "failure"
            if status and status >= 500
            else "healthy"
            if status and status < 400
            else "unknown"
        )
        add(
            "request/" + row["request_id"],
            row["created_at"],
            kind,
            status=status,
            workflow=str(row["workflow_id"]) if row["workflow_id"] else None,
        )
    items = sorted(events.values(), key=lambda e: (e["time"], e["id"]))
    support = []
    oppose = []
    for e in items:
        if e["kind"] == "failure" and when:
            delta = (datetime.fromisoformat(e["time"]) - when).total_seconds()
            if abs(delta) <= data.clock_skew_seconds:
                gaps.append("Clock skew prevents ordering " + e["id"])
            elif delta > 0:
                support.append(e["id"])
            else:
                oppose.append(e["id"])
        elif e["kind"] in ("healthy", "dependency_failure", "test_passed"):
            oppose.append(e["id"])
        elif e["kind"] == "gap":
            gaps.append("Missing observations at " + e["time"])
    if not support:
        gaps.append("No confirmed failure after deployment in this window.")
    gaps.append("Sparse observations. Unobserved intervals remain unknown.")
    return {
        "items": items,
        "gaps": gaps,
        "supporting": support,
        "opposing": oppose,
        "hypothesis": "Possible deployment regression",
        "confidence": "moderate" if support and not oppose else "low",
        "reason": "Contrary observations weaken the correlation."
        if oppose
        else "Sequence alone cannot establish cause.",
        "checks": [
            "Compare failures with the previous build.",
            "Check dependency health and reproduce in isolation.",
        ],
        "root_cause": None,
    }


def read(ctx, q, subject, config):
    ctx.require("incidents.read")
    data, pin = q.incident.resolve(ctx, "incident", Incident)
    if data.build != q.build:
        raise Conflict
    request = builds.Inspect(
        configuration_version=q.configuration_version,
        snapshot=q.snapshot,
        pipeline=q.pipeline,
        run_id=data.run_id,
        environment=data.environment,
    )
    build = builds.read(ctx, request, subject, config)
    if build["artifact"] != data.build:
        raise Conflict
    rows = traces(ctx, data.requests)
    result = timeline(data, build["deployment"], rows, *q.window())
    if "lessons.read" in ctx.actions:
        from .project_lessons import collect

        def advice():
            services = {e.get("service") for e in result["items"]}
            return [
                item
                for item in collect(ctx, "approved", document=q.incident.document_id)
                if item["applicability"] in services
            ]

        result["lessons"] = advice()
    if (
        builds.read(ctx, request, subject, config) != build
        or q.incident.resolve(ctx, "incident", Incident) != (data, pin)
        or traces(ctx, data.requests) != rows
        or ("lessons" in result and result["lessons"] != advice())
    ):
        raise policy.Denied
    return {
        **result,
        "incident_id": data.incident_id,
        "build": data.build,
        "environment": data.environment,
        "commit": build["commit"],
        "deployment": build["deployment"],
        "evidence": [pin, *build["evidence"], *result["items"]],
    }
