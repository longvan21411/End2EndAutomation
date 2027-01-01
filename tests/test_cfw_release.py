import unittest
from typing import get_args

from pydantic import ValidationError

from scripts.check_cfw_release import GATES, Evidence, blockers
from services.ai_agent.agents.project_evaluation import Group, Kind
from services.ai_agent.agents.project_policy import digest


def example():
    labels = {}
    answers = {}
    for group in get_args(Group):
        for index in range(10):
            key = f"{group}_{index}"
            kind = get_args(Kind)[index % 4]
            pins = ["pin"] if kind == "answerable" else []
            labels[key] = {"group": group, "kind": kind, "gold": pins}
            answers[key] = {
                "top": pins,
                "claims": 1,
                "supported": 1,
                "abstained": not pins,
                "invented": False,
            }
    kinds = ("isolation", "injection", "revocation", "restart")
    scenarios = {str(i): kinds[i % 4] for i in range(40)}
    fixture = "sha256:" + digest({"labels": labels, "scenarios": scenarios})
    run = {"fixture": fixture, "answers": answers, "checks": dict.fromkeys(scenarios, True)}
    image = "sha256:" + "a" * 64
    previous = "sha256:" + "b" * 64
    measures = {"cost": 1, "p95_ms": 2000, "recovery_seconds": 90}
    return dict(
        image=image,
        rollback_image=previous,
        scope_digest="sha256:" + "c" * 64,
        signed_review_digest="sha256:" + "d" * 64,
        owner="owner",
        operator="operator",
        gates=dict.fromkeys(GATES, "pass"),
        limits=dict(recall=0.9, group_recall=0.8, grounding=0.98, abstention=0.95, **measures),
        evaluation={
            "project": "cfw",
            "configuration_version": "e" * 64,
            "revision": 1,
            "author": "author",
            "reviewer": "reviewer",
            "approved": True,
            "labels": labels,
            "scenarios": scenarios,
            "baseline": dict(build=previous, **run),
            "candidate": dict(build=image, **run),
        },
        **measures,
    )


class ReleaseTests(unittest.TestCase):
    def test_exact_budget(self):
        self.assertEqual(blockers(Evidence.model_validate(example())), [])

    def test_invalid_manifest(self):
        for key, value in (("scope_digest", None), ("cost", float("nan")), ("p95_ms", True)):
            with self.subTest(key=key), self.assertRaises(ValidationError):
                Evidence.model_validate({**example(), key: value})

    def test_distinct_blockers(self):
        record = Evidence.model_validate(example())
        del record.gates["restore"]
        record.gates["scans"] = "fail"
        record.cost += 1
        record.evaluation.reviewer = record.operator
        record.image = record.rollback_image
        self.assertCountEqual(
            blockers(record),
            [
                "restore missing",
                "scans fail",
                "cost exceeded",
                "independent approval missing",
                "candidate mismatch",
                "rollback image missing",
            ],
        )

    def test_local_failure_survives_aggregate(self):
        record = Evidence.model_validate(example())
        record.evaluation.candidate.answers["terms_0"].top = []
        self.assertEqual(blockers(record), ["terms recall missing or below target"])
