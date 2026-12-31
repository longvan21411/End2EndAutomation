"""Baseline case coverage from confirmed Requirement links and scoped runner receipts."""

from datetime import datetime
from uuid import UUID

from pydantic import Field, model_validator

from ..git.providers import Unavailable
from ..runner import inspection, suites
from ..storage import chat
from . import project_policy as policy
from . import requirement_traceability as trace
from .project_builds import Digest, Label
from .project_requirements import Identifier


class Coverage(policy.Query):
    baseline: Identifier
    profile_revision: int = Field(ge=1, le=2147483647)
    build: Digest
    environment: Label
    since: str | None = Field(default=None, max_length=40)
    until: str | None = Field(default=None, max_length=40)

    @model_validator(mode="after")
    def window(self):
        if any(
            s is not None and not datetime.fromisoformat(s).tzinfo for s in [self.since, self.until]
        ):
            raise ValueError
        if (
            self.since
            and self.until
            and datetime.fromisoformat(self.since) > datetime.fromisoformat(self.until)
        ):
            raise ValueError
        return self


def receipt(ctx, subject, config, a):
    # Reserved keys bind an operator's case/build mapping to an exact job artifact.
    kind, _, key = a["key"].partition("/")
    if kind not in ("suite", "inspection"):
        return []
    try:
        run = UUID(key)
        args = (ctx.db, ctx.owner, subject, ctx.agent, run, "artifact", config)
        report = (
            suites.control(*args, "test_execution")
            if kind == "suite"
            else inspection.control(*args)
        )
    except (ValueError, Unavailable):
        raise policy.Denied from None
    if (
        report["artifact_digest"] != a["digest"]
        or report["status"] != a["outcome"]
        or report["finished_at"] != datetime.fromisoformat(a["observed"])
        or not ctx.db.execute(
            """SELECT 1 FROM ai_agent_jobs WHERE run_id=%s AND expires_at>clock_timestamp()
            AND owner_id=%s AND project=%s""",
            (run, ctx.owner, ctx.agent.id),
        ).fetchone()
    ):
        raise chat.Conflict
    artifact = report["artifact"]
    if kind == "suite":
        return [key for key, status in artifact.get("results", {}).items() if status == "failed"]
    if artifact["build"] != a["build"]:
        raise chat.Conflict
    return [
        r["rule"]
        for r in artifact.get("checks", []) + artifact.get("findings", [])
        if r.get("status") == "failed" and "rule" in r
    ][:32]


def matrix(view, q):
    cases = {}
    runs = {}
    missing = {m["requirement_id"] for m in view["members"]}
    for edge in view["edges"]:
        a = edge["evidence"]
        rid = edge["source"]["requirement_id"]
        if edge["relation"] == "case" and not edge["stale"]:
            case = cases.setdefault(
                (a["key"], a["digest"]), {"case": a, "requirements": [], "runs": []}
            )
            if rid not in case["requirements"]:
                case["requirements"].append(rid)
            missing.discard(rid)
        elif edge["relation"] == "run":
            runs[rid, a["key"]] = edge
    gaps = []
    excluded = []
    for (rid, _), edge in runs.items():
        a = edge["evidence"]
        case = cases.get((a["case"], a["case_digest"]))
        t = datetime.fromisoformat(a["observed"])
        reason = None
        if not case or rid not in case["requirements"]:
            reason = "unmatched case"
        elif edge["stale"]:
            reason = "obsolete revision"
        elif a["build"] != q.build:
            reason = "different build"
        elif a["environment"] != q.environment:
            reason = "different environment"
        elif (q.since and t < datetime.fromisoformat(q.since)) or (
            q.until and t > datetime.fromisoformat(q.until)
        ):
            reason = "outside window"
        if reason:
            excluded.append({"run": a, "reason": reason})
        elif a not in case["runs"]:
            case["runs"].append(a)
    for case in cases.values():
        outcomes = {r["outcome"] for r in case["runs"]}
        case["status"] = (
            "missing"
            if not outcomes
            else next(iter(outcomes))
            if len(outcomes) == 1
            else "unresolved"
        )
        if case["status"] != "passed":
            gaps.append(f"{case['case']['key']} · {case['status']}")
    if missing:
        gaps.append("Requirements without reviewed cases.")
    if view["partial"]:
        gaps.append("Incomplete evidence. Totals withheld.")
    available = bool(cases) and not view["partial"]
    return {
        "items": list(cases.values()),
        "excluded": excluded,
        "missing": sorted(missing),
        "eligible": len(cases) if available else None,
        "passed": sum(c["status"] == "passed" for c in cases.values()) if available else None,
        "gaps": gaps,
        "evidence": [e["evidence"] for e in view["edges"] if e["relation"] in ("case", "run")],
    }


def project(ctx, q, subject, config, authorize):
    ctx.require("tests.read")
    ctx.require("requirements.read")
    resolver = authorize()
    native = trace.Query(
        baseline=UUID(q.baseline), profile_revision=q.profile_revision, build=q.build
    )
    view = trace.graph(ctx.db, (ctx.owner, ctx.agent.id), native, resolver)
    for edge in view["edges"]:
        if edge["relation"] == "run":
            a = edge["evidence"]
            edge["evidence"] = {**a, "failed_steps": receipt(ctx, subject, config, a)}
    return view


def read(ctx, q, subject, config, authorize):
    view = project(ctx, q, subject, config, authorize)
    result = matrix(view, q)
    if project(ctx, q, subject, config, authorize) != view:
        raise policy.Denied
    return result
