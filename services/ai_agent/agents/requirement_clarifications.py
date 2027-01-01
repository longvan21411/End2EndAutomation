"""Questions are derived from evidence. Only explicit reviewer decisions can resolve them."""

from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from . import requirement_conflicts as conflicts
from . import requirement_quality as quality
from .requirement_profile import Description

SKILLS = ("requirement_clarification",)
ACCESS = (*SKILLS, *conflicts.SKILLS, *sorted(quality.SKILLS))


class Ask(conflicts.Analysis):
    proposal: Description | None = None


class Answer(conflicts.Request):
    thread: UUID
    question: UUID
    expected_head: UUID
    target: UUID
    decision: Literal["accept", "reject", "defer"]
    rationale: Description
    answer: Description | None = None
    wording: str | None = Field(default=None, min_length=1, max_length=16000, pattern=r"^[^\x00]+$")

    @model_validator(mode="after")
    def explicit(self):
        if self.decision == "accept":
            if not self.answer or not self.wording:
                raise ValueError("Supply the confirmed answer and revised wording")
        elif self.wording:
            raise ValueError("Only acceptance may edit a draft")
        return self


def questions(rows, issues, report, owner):
    from uuid import uuid4

    groups = {"blocking": [], "advisory": []}

    def add(ids, issue, prompt):
        bucket = "blocking" if issue["severity"] == "blocking" else "advisory"
        groups[bucket].append(
            {
                "question": str(uuid4()),
                "targets": ids,
                "evidence": issue,
                "prompt": prompt,
                "state": "open",
            }
        )

    for row in rows:
        rid = row["requirement_id"]
        for issue in issues[rid]:
            if issue["state"] != "dismissed":
                add(
                    [rid],
                    issue,
                    f"{row['requirement_key']}: {issue['rationale']} "
                    f"What wording should replace it? {issue['suggested_fix']}",
                )
    for issue in report["confirmed"] + report["possible"]:
        add(
            [issue["left"], issue["right"]],
            issue,
            "Which obligation applies and under what conditions? " + issue["rationale"],
        )
    ids = [r["requirement_id"] for r in rows]
    for issue in report["topics"]:
        add(ids, issue, f"What evidence covers the required topic {issue['topic']}?")
    for cycle in report["cycles"]:
        add(
            cycle[:-1],
            {"severity": "blocking", "cycle": cycle},
            "Which dependency should change to break this cycle?",
        )
    return {"owner": owner, **groups}
