"""Reproducible build-specific assessments. Neither observations nor reviews authorize release."""

from collections import defaultdict
from typing import Literal
from uuid import UUID

from ..storage import chat
from ..storage.requirement_drafts import fingerprint
from . import requirement_traceability as trace
from .requirement_conflicts import Request
from .requirement_profile import Description, Name

SKILLS = ("implementation_compliance",)
ACCESS = (*SKILLS, *trace.SKILLS)


class Query(Request):
    baseline: UUID
    build: Name


class Decision(Query):
    digest: trace.Digest
    decision: Literal["acknowledge", "dispute"]
    rationale: Description


def assess(view):
    results = []
    for member in view["members"]:
        rid = member["requirement_id"]
        edges = [e for e in view["edges"] if e["source"]["requirement_id"] == rid]
        cases = set()
        observations = defaultdict(set)
        gaps = set()
        if view["partial"]:
            gaps.add("incomplete_evidence")
        for e in edges:
            a = e.get("evidence")
            if e["stale"]:
                gaps.add("stale")
            elif e["relation"] == "case":
                cases.add((a["key"], a["digest"]))
            elif e["relation"] == "run":
                if a["build"] != view["build"]:
                    continue
                observations[a["case"], a["case_digest"]].add(a["outcome"])
        if not cases:
            gaps.add("no_current_cases")
        if any(not observations[c] for c in cases):
            gaps.add("missing_build_evidence")
        if any("unavailable" in observations[c] for c in cases):
            gaps.add("runner_unavailable")
        status = "insufficient"
        if any("failed" in observations[c] for c in cases):
            status = "contradicted"
        elif "stale" in gaps:
            status = "stale"
        elif not gaps and cases and all(observations[c] == {"passed"} for c in cases):
            status = "supported"
        results.append(
            {
                "requirement_id": rid,
                "revision": member["revision"],
                "status": status,
                "gaps": sorted(gaps),
                "citations": edges,
            }
        )
    report = {
        "baseline": view["baseline"],
        "baseline_digest": view["digest"],
        "build": view["build"],
        "assessments": results,
        "partial": view["partial"],
        "release_authorized": False,
    }
    return {**report, "digest": fingerprint(report)}


def compute(db, scope, payload, resolver):
    query = trace.Query(
        baseline=payload.baseline, build=payload.build, profile_revision=payload.profile_revision
    )
    view = trace.graph(db, scope, query, resolver)
    return assess(view), view["members"]


def sign(db, scope, payload, profile, record_id, *, resolver):
    report, rows = compute(db, scope, payload, resolver)
    if report["digest"] != payload.digest or report["partial"]:
        raise chat.Conflict
    return {**payload.model_dump(mode="json"), "members": rows, "release_authorized": False}
