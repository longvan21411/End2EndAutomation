"""Offline evidence preflight. A clean result still requires independent release authority."""

import sys
from typing import Annotated, Literal

from pydantic import Field, ValidationError

from services.ai_agent.agents.project_builds import Digest
from services.ai_agent.agents.project_evaluation import Code, Manifest, Strict, compare

Rate = Annotated[float, Field(gt=0, le=1)]
Measurement = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class Limits(Strict):
    recall: Rate
    group_recall: Rate
    grounding: Rate
    abstention: Rate
    p95_ms: Measurement
    cost: Measurement
    recovery_seconds: Measurement


class Evidence(Strict):
    image: Digest
    rollback_image: Digest
    scope_digest: Digest
    signed_review_digest: Digest
    owner: Code
    operator: Code
    evaluation: Manifest
    limits: Limits
    p95_ms: Measurement
    cost: Measurement
    recovery_seconds: Measurement
    gates: dict[str, Literal["pass", "fail", "missing"]]


GATES = {
    "scope",
    "accessibility",
    "budgets",
    "regression",
    "scans",
    "migration",
    "restore",
    "rollback",
    "incident",
    "isolation",
    "usage",
    "journeys",
    "independent_review",
}


def blockers(record: Evidence) -> list[str]:
    errors = []
    for gate in sorted(GATES):
        status = record.gates.get(gate, "missing")
        if status != "pass":
            errors.append(f"{gate} {status}")
    if record.gates.keys() - GATES:
        errors.append("unknown gate")
    evaluation = record.evaluation
    if evaluation.project != "cfw" or evaluation.candidate.build != record.image:
        errors.append("candidate mismatch")
    if record.rollback_image == record.image:
        errors.append("rollback image missing")
    if not evaluation.approved or len({record.owner, record.operator, evaluation.reviewer}) < 3:
        errors.append("independent approval missing")
    results = compare(evaluation)
    errors.extend(results["gaps"])
    limits = record.limits
    for metric in ("cost", "p95_ms", "recovery_seconds"):
        if getattr(record, metric) > getattr(limits, metric):
            errors.append(f"{metric} exceeded")
    for name in ("grounding", "abstention"):
        score = results["candidate"][name]
        if not score["total"] or score["passed"] / score["total"] < getattr(limits, name):
            errors.append(f"{name} missing or below target")
    overall = results["candidate"]["recall_at_5"]
    if overall is None or overall < limits.recall:
        errors.append("recall missing or below target")
    for item in results["items"]:
        recall = item["candidate"]["recall_at_5"]
        if recall is None or recall < limits.group_recall:
            errors.append(item["group"] + " recall missing or below target")
    return errors


def main():
    try:
        errors = blockers(Evidence.model_validate_json(sys.stdin.buffer.read()))
    except ValidationError:
        errors = ["invalid or incomplete manifest"]
    print("NO-GO" if errors else "Ready for independent decision", *errors, sep="\n")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
