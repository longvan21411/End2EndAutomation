"""Evidence-indexed business and software documents for independent review."""

import re
from typing import Literal
from uuid import UUID

from pydantic import Field

from . import requirement_conflicts as conflicts
from . import requirement_quality as quality
from .requirement_classification import normalize
from .requirement_profile import Description, Name

SKILLS = ("requirement_generate", "srs_generate")
ACCESS = (*SKILLS, *conflicts.SKILLS, *sorted(quality.SKILLS))


class Generate(conflicts.Analysis):
    scope: Description
    goal: Description
    reviewer: Name


class Reference(conflicts.Request):
    packet: UUID
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")


class Review(Reference):
    outcome: Literal["approve", "reject"]
    rationale: Description


class Freeze(Reference):
    approval: UUID
    name: Name


def render(rows, profile, payload, open_questions):
    policy = profile["policy"]
    analysis = conflicts.report(rows, policy, payload)
    statements = []
    interfaces = []
    exceptions = []
    constraints = []
    for row in rows:
        text = row["wording"]
        if conflicts.PLACEHOLDER.search(text):
            open_questions["blocking"].append(
                {
                    "target": row["requirement_id"],
                    "question": "Resolve the unconfirmed placeholder before approval.",
                }
            )
        ref = f"{row['requirement_key']}@{row['revision']}"
        statements.append({"id": ref, "text": text, "source": row["requirement_id"]})
        if re.search(r"\b(api|interface|endpoint|protocol|client|server)\b", text, re.I):
            interfaces.append(ref)
        if re.search(r"\b(unless|except|failure|error|otherwise)\b", text, re.I):
            exceptions.append(ref)
        for c in normalize(text)["constraints"]:
            constraints.append({"source": ref, "constraint": c})
    blockers = bool(
        open_questions["blocking"]
        or analysis["confirmed"]
        or analysis["cycles"]
        or analysis["partial"]
        or analysis["topics"]
    )
    return {
        "version": "spec-v1",
        "reviewer": payload.reviewer,
        "profile": profile["digest"],
        "business": {
            "proposed_goal": payload.goal,
            "decision_owner": policy["decision_owner"],
            "obligations": [s["id"] for s in statements],
        },
        "srs": {
            "proposed_scope": payload.scope,
            "glossary": policy["glossary"],
            "statements": statements,
            "interfaces": interfaces,
            "constraints": constraints,
            "exceptions": exceptions,
            "acceptance_links": [],
        },
        "members": rows,
        "open_questions": open_questions,
        "analysis": analysis,
        "blocked": blockers,
        "selection": payload.model_dump(mode="json", exclude={"members"}),
    }
