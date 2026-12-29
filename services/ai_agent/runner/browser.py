"""Versioned browser scenario, policy checks and a strict event allowlist."""

import json
import re
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from ..git.providers import Unavailable
from ..git.snapshots import Snapshot
from . import broker

SKILL = "browser_debug"
MANIFEST_BYTES = Path(__file__).with_name("chat.json").read_bytes()
MANIFEST = json.loads(MANIFEST_BYTES)
MANIFEST_DIGEST = sha256(MANIFEST_BYTES).hexdigest()
Image = Annotated[str, Field(pattern=r"^sha256:[a-f0-9]{64}$")]
SHA = Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Target(Strict):
    project: str
    repo: UUID
    revision: SHA
    app: Image
    runner: Image
    client: str = Field(pattern=r"^[A-Za-z0-9_./-]{1,200}$")


class Submit(Strict):
    repo: UUID
    ref: str = Field(default="", max_length=240)
    revision: SHA
    trace_id: int = Field(ge=0, le=127, strict=True)
    operation_id: UUID
    scenario: Literal["chat-v1"]

    @property
    def evidence(self):
        return ()


class Control(Strict):
    action: Literal["status", "cancel", "artifact"]


class Event(Strict):
    kind: Literal["console_error", "page_error", "blocked", "request", "dom", "step_failure"]
    line: int | None = Field(default=None, gt=0, le=1000000)
    status: int | None = Field(default=None, ge=100, le=599)
    json_response: bool | None = Field(default=None, alias="json")
    mounted: bool | None = None
    visible: bool | None = None
    failed: bool | None = None


class Case(Strict):
    trigger: Literal["Enter", "click"]
    outcome: Literal["passed", "failed", "blocked"]
    events: list[Event] = Field(max_length=32)

    @model_validator(mode="after")
    def verify(self):
        if self.outcome == "passed":
            requests = [e for e in self.events if e.kind == "request"]
            if (
                len(requests) != 1
                or not 200 <= (requests[0].status or 0) < 300
                or any(e.kind in {"blocked", "page_error", "step_failure"} for e in self.events)
                or not any(
                    e.kind == "dom" and e.visible and e.mounted and e.failed is False
                    for e in self.events
                )
            ):
                raise ValueError("invalid success")
        return self


class Report(Strict):
    manifest: str = Field(pattern=r"^[a-f0-9]{64}$")
    browser: str = Field(pattern=r"^[0-9.]{1,40}$")
    playwright: Literal["1.66.1"]
    cases: list[Case] = Field(min_length=2, max_length=2)


def authorize(db, owner, subject, agent, request, config):
    if not agent or not all(agent.can("react_express", s) for s in (SKILL, "api_contract_review")):
        raise Unavailable
    try:
        targets = TypeAdapter(list[Target]).validate_json(config["AI_BROWSER_TARGETS"])
    except ValueError:
        raise Unavailable from None
    matches = [
        t
        for t in targets
        if (t.project, t.repo, t.revision) == (agent.id, request.repo, request.revision)
    ]
    if len(matches) != 1:
        raise Unavailable
    target = matches[0]
    snapshot = Snapshot(db, owner, subject, agent, request, config)
    from ..git.policy import permits

    if "source" not in snapshot.policy.options or not permits(snapshot.policy, target.client):
        raise Unavailable
    scenario = broker.digest(
        [
            MANIFEST_DIGEST,
            target.model_dump(mode="json"),
            snapshot.ref,
            snapshot.scope,
            agent.configuration_version,
            request.trace_id,
        ]
    )
    return snapshot, target, scenario


def trace(snapshot, target, index):
    from ..agents.web_graph import build

    report = build(snapshot, "api_contract_review")
    if index >= len(report["traces"]):
        raise Unavailable
    item = report["traces"][index]
    url = item["url"]
    if (
        item["path"] != target.client
        or item["boundary"] != "local"
        or item["method"] != "POST"
        or not url
        or not re.fullmatch(r"/[A-Za-z0-9_-][A-Za-z0-9_/-]{0,199}", url)
        or item.get("proxy", {}).get("strip")
        or {r["trigger"] for r in item["renders"]} != {"Enter", "click"}
    ):
        raise Unavailable
    return item


def submit(db, owner, subject, agent, request, config):
    snapshot, target, scenario = authorize(db, owner, subject, agent, request, config)
    trace(snapshot, target, request.trace_id)
    snapshot.check()
    row = broker.enqueue(snapshot, SKILL, request.operation_id, scenario, request.trace_id)
    return summary(row)


def summary(row):
    return {
        key: row[key]
        for key in (
            "run_id",
            "status",
            "sha",
            "trace_id",
            "scenario_digest",
            "created_at",
            "finished_at",
            "expires_at",
            "attempt",
            "cleanup_pending",
            "artifact_digest",
        )
    }


def recheck(db, row, subject, agent, config):
    request = Submit(
        repo=row["repository_id"],
        revision=row["sha"],
        ref=row["ref"],
        trace_id=row["trace_id"],
        operation_id=row["operation_id"],
        scenario="chat-v1",
    )
    snapshot, target, scenario = authorize(db, row["owner_id"], subject, agent, request, config)
    if scenario != row["scenario_digest"]:
        raise Unavailable
    return snapshot, target


def control(db, owner, subject, agent, run, action, config):
    row = db.execute(
        """SELECT * FROM ai_agent_jobs WHERE run_id=%s AND project=%s
        AND owner_id=%s AND skill=%s AND expires_at>now()""",
        (run, agent.id, owner, SKILL),
    ).fetchone()
    if not row:
        raise Unavailable
    if action == "cancel":
        return summary(broker.cancel(db, run) or row)
    snapshot, _ = recheck(db, row, subject, agent, config)
    snapshot.check()
    result = summary(row)
    if action == "artifact":
        if not row["artifact"] or broker.digest(row["artifact"]) != row["artifact_digest"]:
            raise Unavailable
        result["artifact"] = row["artifact"]
    return result


def evidence(output, item):
    report = Report.model_validate_json(output, strict=True)
    if (
        report.manifest != MANIFEST_DIGEST
        or [c.trigger for c in report.cases] != MANIFEST["triggers"]
    ):
        raise ValueError
    data = report.model_dump(by_alias=True, exclude_none=True)
    data["request"] = {
        key: item[key]
        for key in ("path", "method", "url", "line_start", "line_end", "byte_start", "byte_end")
    }
    for case in data["cases"]:
        case["hops"] = [
            {k: r[k] for k in ("line_start", "handlers", "write", "render")}
            for r in item["renders"]
            if r["trigger"] == case["trigger"]
        ]
    outcomes = {c.outcome for c in report.cases}
    status = "blocked" if "blocked" in outcomes else "failed" if "failed" in outcomes else "passed"
    return status, data


def execute_job(db, job, subject, agent, config, cancelled):
    snapshot, target = recheck(db, job, subject, agent, config)
    item = trace(snapshot, target, job["trace_id"])
    snapshot.check()
    output = broker.execute(
        job["run_id"],
        target.app,
        target.runner,
        [item["url"], item["path"], snapshot.sha],
        cancelled,
    )
    snapshot.check()
    return evidence(output, item)


def work(db, config):
    return broker.work(db, config, SKILL, execute_job)
