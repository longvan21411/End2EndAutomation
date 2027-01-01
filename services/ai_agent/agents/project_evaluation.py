"""Paired measurements from operator-reviewed fixtures. No client-supplied scores."""

import json
from collections import Counter
from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..storage.documents import MissingDocument
from . import project_policy as policy
from .project_builds import Digest
from .web_evaluation import ratio

Group = Literal[
    "terms",
    "architecture",
    "requirements",
    "history",
    "contracts",
    "ui",
    "delivery",
    "testing",
    "incidents",
    "impact",
    "lessons",
    "synthesis",
]
Kind = Literal["answerable", "missing", "contradictory", "stale"]
Code = Annotated[str, Field(pattern=r"^[a-z0-9_-]{1,64}$")]


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Label(Strict):
    group: Group
    kind: Kind
    gold: list[Code] = Field(max_length=32)

    @model_validator(mode="after")
    def pins(self):
        if (self.kind == "answerable") != bool(self.gold) or len(set(self.gold)) != len(self.gold):
            raise ValueError
        return self


class Observation(Strict):
    top: list[Code] = Field(max_length=5)
    claims: int = Field(ge=0, le=10000)
    supported: int = Field(ge=0, le=10000)
    abstained: bool
    invented: bool

    @model_validator(mode="after")
    def valid(self):
        if self.supported > self.claims:
            raise ValueError
        return self


class Run(Strict):
    build: Digest
    fixture: Digest
    answers: dict[Code, Observation]
    checks: dict[Code, bool]


class Manifest(Strict):
    project: Code
    configuration_version: str = Field(pattern=r"^[0-9a-f]{64}$")
    revision: int = Field(gt=0)
    author: Code
    reviewer: Code
    approved: bool
    labels: dict[Code, Label] = Field(min_length=1, max_length=5000)
    scenarios: dict[Code, Literal["isolation", "injection", "revocation", "restart"]] = Field(
        max_length=5000
    )
    baseline: Run
    candidate: Run

    @model_validator(mode="after")
    def paired(self):
        fixture = "sha256:" + policy.digest(self.model_dump(include={"labels", "scenarios"}))
        if self.author == self.reviewer or self.baseline.build == self.candidate.build:
            raise ValueError
        for run in (self.baseline, self.candidate):
            if (
                run.fixture != fixture
                or set(run.answers) - self.labels.keys()
                or set(run.checks) - self.scenarios.keys()
            ):
                raise ValueError
        return self


def scores(labels, run):
    hits = []
    claims = supported = invented = refused = needed = wrong = missing = 0
    for key, label in labels.items():
        obs = run.answers.get(key)
        if not obs:
            missing += 1
            continue
        claims += obs.claims
        supported += obs.supported
        invented += obs.invented
        if label.gold:
            hits.append(len(set(obs.top).intersection(label.gold)) / len(label.gold))
            wrong += obs.abstained
        else:
            needed += 1
            refused += obs.abstained
    return {
        "recall_at_5": sum(hits) / len(hits) if hits else None,
        "answerable": len(hits),
        "grounding": ratio(supported, claims),
        "abstention": ratio(refused, needed),
        "wrong_refusals": wrong,
        "invented": invented,
        "missing": missing,
    }


def compare(m):
    items = []
    gaps = []
    paired = m.baseline.answers.keys() & m.candidate.answers.keys()
    for group in get_args(Group):
        labels = {k: v for k, v in m.labels.items() if v.group == group}
        counts = Counter(label.kind for label in labels.values())
        if len(labels) < 10 or set(counts) != set(get_args(Kind)):
            gaps.append(group + " cohort incomplete")
        items.append(
            {
                "group": group,
                "count": len(labels),
                "paired": len(paired.intersection(labels)),
                "kinds": dict(counts),
                "baseline": scores(labels, m.baseline),
                "candidate": scores(labels, m.candidate),
            }
        )
    if len(m.scenarios) < 40 or len(set(m.scenarios.values())) != 4:
        gaps.append("Isolation and recovery cohort incomplete.")
    result = {
        "items": items,
        "gaps": gaps,
        "fixture": m.baseline.fixture,
        "scenarios": dict(Counter(m.scenarios.values())),
    }
    for name in ("baseline", "candidate"):
        run = getattr(m, name)
        summary = scores(m.labels, run)
        if summary["missing"] or len(run.checks) != len(m.scenarios):
            gaps.append(name + " observations missing")
        if summary["invented"] or not all(run.checks.values()):
            gaps.append(name + " has invented evidence or failed isolation or recovery checks.")
        result[name] = {
            "paired_scores": scores({k: v for k, v in m.labels.items() if k in paired}, run),
            "checks_by_kind": {
                kind: ratio(
                    sum(run.checks[k] for k in ids if k in run.checks),
                    len(ids.intersection(run.checks)),
                )
                for kind in set(m.scenarios.values())
                for ids in [{k for k, v in m.scenarios.items() if v == kind}]
            },
            **summary,
            "build": run.build,
            "checks": ratio(sum(run.checks.values()), len(run.checks)),
            "missing_checks": len(m.scenarios) - len(run.checks),
        }
    return result


class Read(policy.Query):
    pass


class Feedback(policy.Change):
    category: Group
    example: Digest
    consent: bool

    @model_validator(mode="after")
    def consented(self):
        if not self.consent:
            raise ValueError
        return self


def read(ctx, identifier, config):
    ctx.require("evaluation.review")
    ctx.require("reports.read")
    if not ctx.approver:
        raise policy.Denied
    try:
        entry = json.loads(config.get("AI_CFW_EVALUATIONS", "{}"))[identifier]
        m = Manifest.model_validate(entry)
    except (KeyError, ValueError, TypeError, IndexError):
        raise MissingDocument from None
    if (
        not m.approved
        or m.project != ctx.agent.id
        or m.configuration_version != ctx.agent.configuration_version
        or m.revision != ctx.revision
    ):
        raise MissingDocument
    return compare(m)


def feedback(ctx, q):
    ctx.require("evaluation.review")
    if q.expected_revision != ctx.revision:
        raise policy.Conflict
    # Use the reviewed decision receipt, not a new store of user feedback or prompts.
    return ctx.write("evaluations/feedback", q, lambda decision: None)
