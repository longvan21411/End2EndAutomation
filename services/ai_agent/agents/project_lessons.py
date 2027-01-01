"""Explicit corrections scoped to reviewed incident evidence. No chat ingestion."""

import re
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, Field

from ..git.policy import SECRET
from ..storage import project_lessons as store
from ..storage.chat import Conflict
from . import project_builds as builds
from . import project_incidents as incidents
from . import project_policy as policy


def clean(value):
    value = value.strip()
    if (
        not value
        or not value.isprintable()
        or SECRET.search(value)
        or re.search(
            r"(?i)[<>@]|://|\b(?:bearer|password|secret|token|authorization|api[_ -]?key)\b"
            r"|[\w-]{32,}",
            value,
        )
    ):
        raise ValueError
    return value


Text = Annotated[str, Field(max_length=400), AfterValidator(clean)]


class Proposal(policy.Query):
    intent: Literal["propose"]
    summary: Text
    applicability: builds.Label
    pins: list[builds.Pin] = Field(min_length=1, max_length=1)
    expires_at: str = Field(max_length=40)
    supersedes: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")

    @property
    def deadline(self):
        return datetime.fromisoformat(self.expires_at)


class Decision(policy.Query):
    intent: Literal["approve", "reject", "withdraw"]
    expected_version: int = Field(ge=1, le=3)
    rationale: Text


class Read(policy.Query):
    applicability: builds.Label | None = None


def schema(method, path):
    if method == "GET" and path in ("lessons", "lessons/queue", "lessons/history"):
        return Read
    if method == "POST":
        if path == "lessons/proposals":
            return Proposal
        if re.fullmatch(r"lessons/[a-f0-9]{32}/decision", path):
            return Decision
    return None


def resolve(ctx, pin, service):
    ctx.require("incidents.read")
    if not ctx.repo or ctx.visible().get(pin.document_id, {}).get("audience") != "repository":
        raise policy.Denied
    data, proof = pin.resolve(ctx, "incident", incidents.Incident)
    events = [e for e in data.events if e.service == service and e.kind != "gap"]
    if not events:
        raise Conflict
    return {
        **proof,
        "incident": data.incident_id,
        "environment": data.environment,
        "observations": sorted({e.kind for e in events}),
    }


def current(ctx, row):
    pin = builds.Pin(
        document_id=row["pin"]["document_id"], binding_revision=row["pin"]["binding_revision"]
    )
    if resolve(ctx, pin, row["applicability"]) != row["pin"]:
        raise Conflict


def collect(ctx, view, service=None, document=None):
    items = []
    for row in store.listing(ctx, view, service):
        if document and row["pin"]["document_id"] != document:
            continue
        try:
            current(ctx, row)
        except (Conflict, policy.Denied):
            continue
        lid = row["lesson_id"]
        item = {
            "id": lid.hex,
            "version": row["version"],
            "state": row["state"],
            "summary": row["summary"],
            "applicability": row["applicability"],
            "pin": row["pin"],
            "expires_at": row["expires_at"].isoformat(),
            "can_withdraw": row["proposer"] == ctx.owner
            and "lessons.withdraw" in ctx.actions
            and row["state"] in ("approved", "pending"),
        }
        if view == "history":
            item["history"] = store.history(ctx, lid)
        if row["supersedes"]:
            item["supersedes"] = row["supersedes"].hex
        items.append(item)
        if len(items) == 25:
            break
    return items


def read(ctx, path, q):
    view = {"lessons": "approved", "lessons/queue": "queue", "lessons/history": "history"}[path]
    ctx.require("sources.search")
    ctx.require("incidents.read")
    if view == "queue":
        ctx.require("lessons.review")
        if not ctx.approver:
            raise policy.Denied
    elif view == "approved":
        ctx.require("lessons.read")
    elif not set(ctx.actions).intersection(
        {"lessons.propose", "lessons.review", "lessons.withdraw"}
    ):
        raise policy.Denied
    items = collect(ctx, view, q.applicability)
    if items != collect(ctx, view, q.applicability):
        raise policy.Denied
    return {"items": items, "evidence": [i["pin"] for i in items]}


def change(ctx, path, q):
    proposing = isinstance(q, Proposal)
    withdrawing = q.intent == "withdraw"
    ctx.require(
        "lessons.propose" if proposing else "lessons.withdraw" if withdrawing else "lessons.review"
    )
    if not proposing and not withdrawing and not ctx.approver:
        raise policy.Denied
    digest = policy.digest([ctx.agent.id, ctx.revision, path, q.model_dump()])
    old = store.replay(ctx, digest)
    if proposing:
        pin = resolve(ctx, q.pins[0], q.applicability)
        try:
            valid = q.deadline.tzinfo and datetime.now(UTC) < q.deadline <= datetime.fromisoformat(
                pin["expires_at"]
            )
        except ValueError:
            valid = False
        if not valid:
            raise Conflict
        if q.supersedes:
            previous = store.get(ctx, q.supersedes)
            if previous["proposer"] != ctx.owner:
                raise policy.Denied
            if (
                previous["pin"] != pin
                or previous["applicability"] != q.applicability
                or previous["state"] != "approved"
                or previous["expires_at"] <= datetime.now(UTC)
            ):
                raise Conflict
        lid = old["lesson_id"] if old else store.propose(ctx, q, pin)
        version = 1
    else:
        lid = path.split("/")[1]
        row = store.get(ctx, lid)
        if (row["proposer"] == ctx.owner) != withdrawing:
            raise policy.Denied
        current(ctx, row)
        version = q.expected_version + 1
        if not old:
            if row["state"] != "pending" and not (withdrawing and row["state"] == "approved"):
                raise Conflict
            if not withdrawing and row["policy_revision"] != ctx.revision:
                raise Conflict
            if q.intent == "approve" and row["supersedes"]:
                ctx.require("lessons.withdraw")
                store.supersede(ctx, row["supersedes"])
            store.decide(ctx, lid, q)
    if not old:
        store.record(ctx, lid, q, digest, version)
    saved = store.get(ctx, lid)
    current(ctx, saved)
    if saved["version"] != version or saved["expires_at"] <= datetime.now(UTC):
        raise Conflict
    return {"id": saved["lesson_id"].hex, "version": version, "state": saved["state"]}
