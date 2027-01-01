"""Closed set of read plans. Clients cannot supply edges, skills or budgets."""

import re
from typing import Literal

from pydantic import Field, model_validator

from . import project_git, project_requirements, project_tests
from . import project_policy as policy
from .project_requirements import Identifier


class Preview(policy.Query):
    session_id: Identifier
    intent: Literal["baseline", "verification"]
    baseline: Identifier
    profile_revision: int = Field(ge=1, le=2147483647)
    coverage: project_tests.Coverage | None = None
    source: project_git.Evidence | None = None

    @model_validator(mode="after")
    def validate_targets(self):
        if self.source and (self.source.operation != "file" or not self.source.commit):
            raise ValueError
        if (self.intent == "verification") != bool(self.coverage or self.source):
            raise ValueError
        if self.coverage and (
            self.coverage.baseline != self.baseline
            or self.coverage.profile_revision != self.profile_revision
        ):
            raise ValueError
        if any(
            q and q.configuration_version != self.configuration_version
            for q in (self.source, self.coverage)
        ):
            raise ValueError
        return self

    def tasks(self):
        result = {
            "requirements": project_requirements.Evidence(
                configuration_version=self.configuration_version,
                baseline_id=self.baseline,
                profile_revision=self.profile_revision,
            )
        }
        if self.source:
            result["git"] = self.source
        if self.coverage:
            result["tests"] = self.coverage
        return result


class Progress(policy.Query):
    pass


class Execute(Progress):
    intent: Literal["execute"]
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")


class Cancel(Progress):
    intent: Literal["cancel"]


def schema(method, operation):
    if operation == "plans" and method == "POST":
        return Preview
    match = re.fullmatch(r"plans/[0-9a-f]{32}(?:/(execute|cancel))?", operation)
    if match:
        return {
            ("GET", None): Progress,
            ("POST", "execute"): Execute,
            ("POST", "cancel"): Cancel,
        }.get((method, match[1]))


def specification(q, connection):
    return {
        "connection": connection,
        "request": q.model_dump(mode="json"),
        "roles": list(q.tasks()),
        "seconds": 30,
        "parallel": 2,
        "attempts": 2,
        "model_calls": 0,
        "tokens": 0,
    }
