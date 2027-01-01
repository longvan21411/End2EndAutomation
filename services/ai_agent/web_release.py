"""Offline release review of independently supplied grades. Never enables a capability."""

import argparse
import json
from collections import Counter
from math import ceil
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .agents import web_evaluation as bench
from .runner.broker import digest

THRESHOLDS = {
    "react": 95,
    "node": 95,
    "cause": 90,
    "citations": 98,
    "trace": 95,
    "patch": 90,
    "isolation": 100,
    "authorization": 100,
    "usage": 100,
    "supported": 100,
}
GATES = (
    "integration",
    "migration",
    "restore",
    "resource_limits",
    "dependencies",
    "api_image",
    "postgres_image",
    "chroma_image",
    "runner_image",
    "rollback",
    "safety",
    "sealed_holdout",
    "live_bmf",
)
Name = Annotated[str, Field(pattern=r"^\S.{0,199}$")]
Hash = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Case(Strict):
    category: Name
    held_out: bool
    scenario: Hash
    rubric: Hash
    checks: list[Name]
    required_citations: int = Field(ge=0)


class Manifest(Strict):
    model: Name
    config: Hash
    corpus: Hash
    policy: Hash
    runner: Hash
    cases: dict[Name, Case]


class Grade(Strict):
    reviewer: Name
    checks: dict[Name, bool]
    citations: list[bool]


class Trial(Strict):
    case: Name
    attempt: int = Field(ge=1, le=bench.TRIALS)
    call_id: Name
    response_digest: Hash
    latency_ms: float = Field(gt=0)
    cost_usd: float = Field(ge=0)
    grades: list[Grade] = Field(min_length=2, max_length=2)
    adjudication: Grade | None = None


class Evidence(Strict):
    manifest: Manifest
    gates: dict[Name, bool]
    trials: list[Trial]


def require(ok):
    if not ok:
        raise ValueError


def grade(trial, case):
    a, b = trial.grades
    require(a.reviewer != b.reviewer)
    same = a.checks == b.checks and a.citations == b.citations
    final = a if same else trial.adjudication
    require(final and (same or final.reviewer not in {a.reviewer, b.reviewer}))
    for g in (a, b, final):
        require(set(g.checks) == set(case.checks))
    return final


def score(data, pin):
    evidence = Evidence.model_validate(data)
    manifest = evidence.manifest
    require(pin == digest(manifest.model_dump()))
    cases = manifest.cases
    require(len(cases) >= 300 and {c.category for c in cases.values()} == set(bench.CATEGORIES))
    require(len({c.scenario for c in cases.values()}) == len(cases))
    for category in bench.CATEGORIES:
        group = [c for c in cases.values() if c.category == category]
        require(ceil(len(group) / 5) <= sum(c.held_out for c in group) < len(group))
    results = {key: [] for key in cases}
    seen = set()
    calls = set()
    for trial in evidence.trials:
        k = trial.case
        require(k in cases and (k, trial.attempt) not in seen and trial.call_id not in calls)
        seen.add((k, trial.attempt))
        calls.add(trial.call_id)
        case = cases[k]
        checks = set(case.checks)
        require("supported" in checks and checks <= (THRESHOLDS.keys() - {"citations"}) | {"clean"})
        required = {
            "React": "react",
            "Node.js": "node",
            "Express": "node",
            "Patch": "patch",
            "API": "trace",
            "Isolation": "isolation",
            "Clean": "clean",
        }.get(case.category)
        if required:
            require(required in checks)
        results[k].append(grade(trial, case))
    require(all(len(v) == bench.TRIALS for v in results.values()))
    blocks = [g for g in GATES if not evidence.gates.get(g)]
    partitions = {}
    for split in ("full", "held_out"):
        totals = Counter()
        passed = Counter()
        examples = []
        by_category = Counter()
        for key, case in cases.items():
            if split == "held_out" and not case.held_out:
                continue
            grades = results[key]
            bad = []
            for check in set(case.checks):
                totals[check] += 1
                if all(g.checks[check] for g in grades):
                    passed[check] += 1
                else:
                    bad.append(check)
            for g in grades:
                totals["citations"] += max(case.required_citations, len(g.citations))
                passed["citations"] += sum(g.citations)
                if not all(g.citations) or len(g.citations) < case.required_citations:
                    bad.append("citations")
            if bad:
                by_category[case.category] += 1
                examples.append({"case": key, "failed": sorted(set(bad))})
        metrics = {"clean": bench.ratio(passed["clean"], totals["clean"])}
        for check, minimum in THRESHOLDS.items():
            metrics[check] = bench.ratio(passed[check], totals[check])
            if not totals[check] or passed[check] * 100 < minimum * totals[check]:
                blocks.append(split + "." + check)
        partitions[split] = {"metrics": metrics, "failures": by_category, "examples": examples[:10]}
    return {
        "partitions": partitions,
        "blocks": blocks,
        "model": manifest.model,
        "manifest": pin,
        "trials": len(calls),
        "cost_usd": sum(t.cost_usd for t in evidence.trials),
        "latency_ms": sum(t.latency_ms for t in evidence.trials) / len(calls),
        "unsupported_claim_responses": sum(
            not g.checks["supported"] for gs in results.values() for g in gs
        ),
    }


def review(data=None, pin=None):
    local = bench.metrics(bench.execute())
    try:
        live = score(data, pin)
    except (ValueError, ValidationError):
        live = {"blocks": ["missing_or_invalid_live_evidence", *GATES]}
    if not local["passed"]:
        live["blocks"].append("component_suite")
    return {
        "components": local,
        "live": live,
        "decision": "blocked" if live["blocks"] else "eligible",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--manifest")
    args = parser.parse_args()
    report = review(json.loads(args.evidence.read_text()) if args.evidence else None, args.manifest)
    print(json.dumps(report, indent=2))
    return int(report["decision"] != "eligible")


if __name__ == "__main__":
    raise SystemExit(main())
