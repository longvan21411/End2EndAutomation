"""Static journey candidates and separately authorized, completed UI observations."""

from typing import Literal
from uuid import UUID

from pydantic import Field

from ..git import browse, snapshots, telemetry
from ..git.providers import Unavailable
from ..runner import browser, inspection
from ..storage.chat import Conflict
from . import project_policy as policy
from . import web_graph, web_profile
from .project_architecture import Document
from .project_code import Snapshot
from .system.react_express import CONTRACT


class Trace(policy.Query):
    snapshot: Snapshot
    journey_id: Literal["click", "Enter"]
    component: str = Field(pattern=r"^[a-zA-Z_$][a-zA-Z0-9_$.]{0,119}$")
    build: browser.Image
    inspection_id: Document | None = None
    viewport: int | None = Field(default=None, ge=1, le=16384)


def timeline(report, request, client):
    choices = [
        (t, r)
        for t in report["traces"]
        for r in t["renders"]
        if r.get("component") == request.component
        and r["trigger"] == request.journey_id
        and r["path"] == client
    ]
    if len(choices) != 1:
        return [], ["Missing or ambiguous component event. No unique path established."]
    trace, render = choices[0]
    events = []
    gaps = list(report["limitations"])

    def add(description, source, path=None):
        events.append(
            {
                "description": description,
                "path": source.get("path", path),
                "line": source["line_start"],
            }
        )

    add(f"{request.component} · {render['event']} · {request.journey_id}", render)
    add(f"{trace['transport']} · {trace['method'] or 'unresolved method'}", trace)
    if len(trace["candidates"]) == 1:
        key = trace["candidates"][0]
        route = report["routes"][key]
        add(f"Mounted {route['method']} {route['route']}", route)
        for item in route.get("responses", [])[:8]:
            add(f"Possible response · {item['status'] or 'unknown status'}", item)
        gaps.extend(render.get("findings", {}).get(key, []))
    else:
        gaps.append("Server path unresolved.")
    if render.get("write"):
        add(
            "Possible state update · " + (render.get("state") or "unknown"), render["write"], client
        )
    if render.get("render"):
        add("Possible render", render["render"], client)
    return events, gaps


def observations(report, width):
    artifact = report["artifact"]
    if not report["finished_at"] or report["status"] not in ("failed", "passed", "blocked"):
        raise Conflict
    views = []
    findings = []
    if artifact.get("viewport"):
        w, h = artifact["viewport"]
        views.append({"width": w, "height": h, "status": report["status"]})
    views.extend(
        {k: env[k] for k in ("width", "height", "mode", "status", "id")}
        for env in artifact.get("environments", [])
    )
    if width:
        views = [view for view in views if view["width"] == width]
        if not views:
            raise Conflict
    ids = {view["id"] for view in views if "id" in view}
    for finding in [*artifact.get("checks", []), *artifact.get("findings", [])]:
        if finding.get("status") in ("pass", "inapplicable"):
            continue
        environments = ids.intersection(finding.get("environments", []))
        if "environments" in finding and not environments:
            continue
        findings.append(
            {
                k: finding[k]
                for k in ("element", "rule", "status", "task", "criterion", "fingerprint")
                if k in finding
            }
            | {"environments": sorted(environments)}
        )
    return {
        "inspection_id": str(report["run_id"]),
        "digest": report["artifact_digest"],
        "status": report["status"],
        "observed_at": report["finished_at"].isoformat(),
        "expires_at": report["expires_at"].isoformat(),
        "scenario": artifact["scenario"],
        "viewports": views,
        "findings": findings[:100],
        "truncated": len(findings) > 100,
        "manual_outstanding": report.get("manual", {}).get("outstanding", []),
        "trace_id": report["trace_id"],
    }


def inspection_read(ctx, subject, config, run, snapshot, build, width=None):
    report = inspection.control(
        ctx.db, ctx.owner, subject, ctx.agent, UUID(run), "artifact", config
    )
    if report["sha"] != snapshot.commit or report["artifact"]["build"] != build:
        raise Conflict
    if not ctx.db.execute(
        """SELECT 1 FROM ai_agent_jobs WHERE run_id=%s AND owner_id=%s
        AND project=%s AND repository_id=%s AND ref=%s AND expires_at>clock_timestamp()
        AND artifact_digest=%s""",
        (
            run,
            ctx.owner,
            ctx.agent.id,
            snapshot.repository_id,
            snapshot.ref,
            report["artifact_digest"],
        ),
    ).fetchone():
        raise policy.Denied
    return observations(report, width)


def read(ctx, q, subject, config):
    ctx.require("experience.read")
    ctx.require("repository.read")
    if not all(
        ctx.agent.can("react_express", s)
        for s in (CONTRACT, "express_route_analysis", "react_state_analysis")
    ):
        raise policy.Denied
    request = web_profile.ProfileRequest(
        repo=q.snapshot.repository_id, ref=q.snapshot.ref, revision=q.snapshot.commit or ""
    )
    try:
        with telemetry.capture(1):
            snap = snapshots.Snapshot(ctx.db, ctx.owner, subject, ctx.agent, request, config)
            request.revision = snap.sha
            target = inspection.authorized_target(subject, ctx.agent, request, config)
            if target.app != q.build:
                raise Conflict
            if "source" not in snap.policy.options:
                raise policy.Denied
            frozen = q.snapshot.model_copy(update={"commit": snap.sha})

            def observe():
                if q.inspection_id:
                    return inspection_read(
                        ctx, subject, config, q.inspection_id, frozen, q.build, q.viewport
                    )

            observed = observe()
            report = web_graph.build(snap, CONTRACT)
            events, gaps = timeline(report, q, target.client)
            if not observed:
                gaps.append("No inspection selected.")
            elif observed["status"] != "passed" or observed["truncated"]:
                gaps.append("Inspection failed or has incomplete evidence.")
            if (
                observe() != observed
                or inspection.authorized_target(subject, ctx.agent, request, config) != target
            ):
                raise policy.Denied
            snap.check()
    except browse.Stale:
        raise Conflict from None
    except (Unavailable, TimeoutError):
        raise policy.Denied from None
    pin = frozen.model_dump()
    evidence = [{**pin, **e} for e in events]
    if observed:
        evidence.append(
            {**pin, "build": q.build, "run_id": q.inspection_id, "digest": observed["digest"]}
        )
    return {
        "items": events,
        "snapshot": pin,
        "build": q.build,
        "inspection": observed,
        "mode": "static",
        "evidence": evidence,
        "gaps": gaps,
    }
