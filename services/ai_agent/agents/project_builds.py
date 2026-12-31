"""Read independently reviewed pipeline inventories through native source and Git ACLs."""

import json
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from ..git import browse, snapshots, telemetry
from ..git.providers import Unavailable
from ..rag import ingest
from ..storage.chat import Conflict
from ..storage.documents import MissingDocument
from . import project_policy as policy
from . import web_profile
from .project_architecture import Document
from .project_code import Snapshot
from .project_git import Sha
from .project_interfaces import unique
from .system import cicd

Label = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,79}$")]
Digest = Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]
Status = Literal["passed", "failed", "cancelled", "skipped", "missing", "running"]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Pin(Record):
    document_id: Document
    binding_revision: int = Field(ge=1, le=2147483647)

    def resolve(self, ctx, category, schema):
        ctx.require("sources.search")
        doc = ctx.visible().get(self.document_id)
        if not ctx.agent.can("research", "knowledge") or not doc or doc["category"] != category:
            raise policy.Denied
        if doc["revision"] != self.binding_revision:
            raise Conflict
        try:
            path = ingest.original(ctx.options, self.document_id, doc["document_revision"])
            with path.open("rb") as stream:
                raw = stream.read(262145)
            if len(raw) > 262144 or ingest.digest(raw) != doc["digest"]:
                raise Conflict
            json.loads(raw.decode(), object_pairs_hook=unique)
            data = schema.model_validate_json(raw)
        except (ValueError, RecursionError, OSError):
            raise Conflict from None
        return data, {
            **self.model_dump(),
            "digest": doc["digest"],
            "revision": doc["document_revision"],
            "authority": doc["authority"],
            "expires_at": doc["expires_at"].isoformat(),
        }


class Inspect(policy.Query):
    pipeline: Pin
    snapshot: Snapshot
    run_id: Label
    environment: Label


class Stage(Record):
    name: Label
    status: Status
    inputs: list[Label] = Field(max_length=16)
    outputs: list[Label] = Field(max_length=16)
    failed_step: Label | None = None


class Observation(Record):
    environment: Label
    commit: Sha
    artifact: Digest
    status: Status
    approval: Label | None = None
    observed_at: AwareDatetime


class Run(Record):
    run_id: Label
    version: Label
    status: Status
    artifact: Digest | None
    stages: list[Stage] = Field(min_length=1, max_length=40)
    built_at: AwareDatetime
    promotions: list[Observation] = Field(max_length=32)
    deployments: list[Observation] = Field(max_length=32)


class Inventory(Record):
    repository_id: Document
    ref: Label
    commit: Sha
    pipeline: Label
    issuer: Label
    verified_at: AwareDatetime
    expires_at: AwareDatetime
    runs: list[Run] = Field(min_length=1, max_length=64)

    @model_validator(mode="after")
    def validate_runs(self):
        if len({r.run_id for r in self.runs}) != len(self.runs):
            raise ValueError
        for r in self.runs:
            if r.built_at > self.verified_at or any(
                o.observed_at > self.verified_at for o in r.promotions + r.deployments
            ):
                raise ValueError
            if r.status == "passed" and (
                not r.artifact
                or not any(s.status == "passed" for s in r.stages)
                or any(s.status not in ("passed", "skipped") for s in r.stages)
            ):
                raise ValueError
        return self


def project(data, q, pin):
    now = datetime.now(UTC)
    if not data.verified_at <= now < data.expires_at:
        raise Conflict
    run = next((r for r in data.runs if r.run_id == q.run_id), None)
    if not run:
        raise MissingDocument
    gaps = []

    def match(records, kind):
        matches = [
            o
            for o in records
            if o.environment == q.environment
            and o.artifact == run.artifact
            and o.commit == data.commit
            and o.observed_at >= run.built_at
        ]
        if not matches:
            gaps.append(f"Missing matching {kind} record for this environment and artifact.")
            return None
        last = max(o.observed_at for o in matches)
        latest = [o for o in matches if o.observed_at == last]
        if len(latest) != 1:
            gaps.append(f"Ambiguous {kind} records.")
            return None
        if latest[0].status != "passed":
            gaps.append(f"{kind.capitalize()} {latest[0].status}.")
        return latest[0].model_dump(mode="json")

    promotion = match(run.promotions, "promotion")
    deployment = match(run.deployments, "deployment")
    if run.status != "passed":
        gaps.append(f"Build {run.status}.")
    evidence = {
        **pin,
        "commit": data.commit,
        "repository_id": data.repository_id,
        "ref": data.ref,
        "run_id": q.run_id,
        "artifact": run.artifact,
    }
    return {
        **data.model_dump(mode="json", exclude={"runs"}),
        **run.model_dump(mode="json", exclude={"promotions", "deployments", "stages"}),
        "environment": q.environment,
        "promotion": promotion,
        "deployment": deployment,
        "items": [s.model_dump() for s in run.stages],
        "gaps": gaps,
        "evidence": [evidence],
    }


def read(ctx, q, subject, config):
    ctx.require("builds.read")
    ctx.require("repository.read")
    if not ctx.agent.can("cicd", cicd.SKILL):
        raise policy.Denied
    data, pin = q.pipeline.resolve(ctx, "build", Inventory)
    if (data.repository_id, data.ref) != (
        q.snapshot.repository_id,
        q.snapshot.ref,
    ) or q.snapshot.commit not in (None, data.commit):
        raise Conflict
    request = web_profile.ProfileRequest(
        repo=data.repository_id, ref=data.ref, revision=data.commit
    )
    try:
        with telemetry.capture(1):
            snap = snapshots.Snapshot(ctx.db, ctx.owner, subject, ctx.agent, request, config)
            result = project(data, q, pin)
            snap.check()
    except browse.Stale:
        raise Conflict from None
    except (Unavailable, TimeoutError):
        raise policy.Denied from None
    if q.pipeline.resolve(ctx, "build", Inventory) != (
        data,
        pin,
    ) or data.expires_at <= datetime.now(UTC):
        raise policy.Denied
    return result
