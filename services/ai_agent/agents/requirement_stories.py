"""Derive proposed work items without supplying missing test oracles."""

import re
from uuid import UUID

from pydantic import Field

from . import requirement_conflicts as conflicts
from . import requirement_quality as quality
from .requirement_classification import normalize
from .requirement_extraction import EXCEPTION, MODAL, PREFIX
from .requirement_profile import Description, Name

SKILLS = ("user_story_generate", "acceptance_criteria_generate")
ACCESS = (*SKILLS, *conflicts.SKILLS, *sorted(quality.SKILLS))
ADVERSE = re.compile(
    r"\b(?:fail(?:s|ure|ed)?|invalid|denied|reject(?:ed)?|timeout|error|missing)\b", re.I
)
OBSERVED = re.compile(
    r"\b(?:return|display|show|send|record|save|reject|deny|emit|log|create|delete)\s+\S", re.I
)


class Generate(conflicts.Selection):
    epic: Name
    feature: Name
    persona: Name
    need: Description
    benefit: Description
    previous: UUID | None = None


class Ready(conflicts.Request):
    story: UUID
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    rationale: Description


def scenarios(row, story_id):
    text = row["wording"]
    rid = row["requirement_id"]
    source = {"requirement_id": rid, "revision": row["revision"]}
    modal = MODAL.search(text)
    trigger = None
    exception = EXCEPTION.search(text)
    guard = text[exception.start() :] if exception else None
    main = text[: exception.start()] if exception else text
    if modal and PREFIX.match(main) and "," in main[: modal.start()]:
        trigger = main.split(",", 1)[0]
    elif modal:
        tail = re.search(r"\b(?:when|if|upon|after|while|during)\b", main[modal.end() :], re.I)
        if tail:
            trigger = main[modal.end() + tail.start() :].rstrip(". ")
    action = main[modal.end() :] if modal else ""
    if trigger and trigger in action:
        action = action.split(trigger)[0]
    measures = normalize(action)["constraints"]
    unknown = []
    if conflicts.PLACEHOLDER.search(text):
        unknown.append("placeholder")
    if measures and modal and modal[2]:
        unknown.append("negated_bound")
    if not trigger:
        unknown.append("trigger")
    if quality.analyze_single(rid, row["revision"], text, quality.SKILLS):
        unknown.append("quality_review")
    if not modal or not action.strip(" .") or modal[1].lower() == "should":
        unknown.append("obligation")
    if not measures and not OBSERVED.search(action):
        unknown.append("observable_outcome")
    if any(not m["operator"] or not m["normalized_unit"] for m in measures):
        unknown.append("threshold")
    kind = "failure" if ADVERSE.search(main) else "success"
    base = {
        "id": f"{story_id}/{rid}/outcome",
        "source": source,
        "path": kind,
        "given": None,
        "when": trigger,
        "then": text,
        "exception": guard,
        "unknown": unknown,
    }
    if modal:
        base["given"] = main[: modal.start()].split(",")[-1].strip() or None
        if not base["given"]:
            unknown.append("actor")
    yield base
    for index, m in enumerate(measures):
        if m["operator"] and m["normalized_unit"] and not modal[2]:
            yield {
                **base,
                "id": f"{story_id}/{rid}/boundary-{index}",
                "path": "boundary",
                "boundary": m["original"],
                "at_limit": "excluded" if m["operator"] in ("lt", "gt") else "included",
            }


def generate(payload, rows, story_id, revision, policy):
    criteria = [c for r in rows for c in scenarios(r, story_id)]
    unknown = [k for k in ("success", "failure") if not any(c["path"] == k for c in criteria)]
    if any(c["unknown"] for c in criteria):
        unknown.append("incomplete_criteria")
    report = conflicts.report(rows, policy, conflicts.Analysis(members=payload.members))
    if any(report[k] for k in ("partial", "confirmed", "possible", "topics")):
        unknown.append("consistency_review")
    return {
        "story_id": story_id,
        "revision": revision,
        "members": rows,
        "previous": str(payload.previous) if payload.previous else None,
        "proposal": {
            "epic_id": f"{story_id}/epic",
            "feature_id": f"{story_id}/feature",
            "story": f"As a {payload.persona}, I need {payload.need} so that {payload.benefit}.",
            "epic": payload.epic,
            "feature": payload.feature,
            "persona": payload.persona,
            "need": payload.need,
            "benefit": payload.benefit,
        },
        "criteria": criteria,
        "unknown": unknown,
    }
