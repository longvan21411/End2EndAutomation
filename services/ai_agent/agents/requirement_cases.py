"""Data-only, criterion-pinned test proposals. No runner or command interface."""

import operator
from decimal import Decimal
from uuid import UUID

from ..storage import chat
from ..storage import requirement_records as records
from ..storage.requirement_drafts import fingerprint
from . import requirement_stories as stories
from .requirement_classification import normalize
from .requirement_conflicts import Request
from .requirement_profile import Description
from .requirement_traceability import Digest

SKILLS = ("test_scenario_generate", "test_case_generate", "test_coverage_analysis")
ACCESS = (*SKILLS, *stories.SKILLS)
OPS = {
    "le": operator.le,
    "lt": operator.lt,
    "gt": operator.gt,
    "ge": operator.ge,
    "eq": operator.eq,
}


class Generate(Request):
    story: UUID


class Review(Request):
    plan: UUID
    digest: Digest
    rationale: Description


def samples(c):
    if c["path"] == "boundary":
        limits = normalize(c["boundary"])["constraints"]
        if len(limits) == 1 and limits[0]["operator"] in OPS:
            limit = limits[0]
            n = Decimal(limit["value"])
            step = Decimal(1).scaleb(min(0, n.as_tuple().exponent))
            for delta in (-1, 0, 1):
                value = n + delta * step
                yield (
                    "boundary",
                    {
                        "observed": str(value),
                        "unit": limit["unit"],
                        "satisfies_bound": OPS[limit["operator"]](value, n),
                    },
                )
        else:
            yield "boundary", {"unknown": True}
    else:
        yield ("negative" if c["path"] == "failure" else "positive"), {}
        if c["path"] == "failure" or "dependency" in (c["then"] or "").lower():
            yield "integration", {"simulated_event": c["when"]}


def derive(story):
    cases = []
    seen = set()
    for c in story["criteria"]:
        for kind, sample in samples(c):
            signature = fingerprint([kind, c["given"], c["when"], c["then"], sample])
            flags = list(c["unknown"])
            if not c["then"] or sample.get("unknown"):
                flags.append("missing_oracle")
            if signature in seen:
                flags.append("duplicate")
            seen.add(signature)
            item = {
                "criterion": c["id"],
                "story_revision": story["revision"],
                "source": c["source"],
                "kind": kind,
                "prerequisites": ["Isolated synthetic fixture", c["given"]],
                "inputs": {"fixture": "synthetic-01", **sample},
                "steps": [
                    "Reset the fixture.",
                    c["when"],
                    "Compare the observation with the oracle.",
                ],
                "expected": None if flags and "duplicate" not in flags else c["then"],
                "exception": c["exception"],
                "cleanup": "Discard the fixture and stub data.",
                "flags": flags,
            }
            item["digest"] = fingerprint(item)
            item["key"] = "case-" + item["digest"]
            cases.append(item)
            if len(cases) > 256:
                raise chat.Conflict
    return cases


def generate(db, scope, payload, profile, record_id):
    story = records.read(db, scope, "stories", payload.story)
    state = records.story_status(db, scope, payload.story, payload.profile_revision)
    if state not in {"ready", "draft"} or story["profile_revision"] != payload.profile_revision:
        raise chat.Conflict
    cases = derive(story)
    return {
        "story": str(payload.story),
        "members": story["members"],
        "cases": cases,
        "digest": fingerprint([story["digest"], cases]),
        "status": "proposal",
        "planned": 0,
        "verified": 0,
    }


def review(db, scope, payload, profile, record_id):
    plan = records.read(db, scope, "cases", payload.plan)
    if (
        plan["digest"] != payload.digest
        or not plan["cases"]
        or any(c["flags"] or not c["expected"] for c in plan["cases"])
        or records.story_status(db, scope, plan["story"], payload.profile_revision) != "ready"
        or db.execute(
            """SELECT 1 FROM ai_req_records WHERE owner_id=%s AND project=%s
            AND kind='case-reviews' AND receipt->>'digest'=%s""",
            (*scope, payload.digest),
        ).fetchone()
    ):
        raise chat.Conflict
    return {
        **payload.model_dump(mode="json"),
        "members": plan["members"],
        "story": plan["story"],
        "cases": plan["cases"],
        "status": "reviewed",
        "verified": 0,
        "planned": len({c["source"]["requirement_id"] for c in plan["cases"]}),
    }
