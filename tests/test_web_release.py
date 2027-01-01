import unittest

from services.ai_agent import web_release as release
from services.ai_agent.agents import web_evaluation as bench
from services.ai_agent.runner.broker import digest


def evidence():
    cases = {}
    trials = []
    for key, category, x, label in bench.cases():
        checks = ["supported", "usage", "authorization", "cause"]
        if category in ("React", "Node.js", "Express", "API", "Patch", "Isolation", "Clean"):
            checks.append(
                {
                    "React": "react",
                    "Node.js": "node",
                    "Express": "node",
                    "API": "trace",
                    "Patch": "patch",
                    "Isolation": "isolation",
                    "Clean": "clean",
                }[category]
            )
        cases[key] = {
            "scenario": digest(x),
            "category": category,
            "held_out": key.endswith("-4"),
            "checks": checks,
            "rubric": digest(label),
            "required_citations": 1,
        }
        for i in (1, 2):
            trials.append(
                {
                    "case": key,
                    "attempt": i,
                    "call_id": key + str(i),
                    "response_digest": digest(key),
                    "latency_ms": 20,
                    "cost_usd": 0.01,
                    "grades": [
                        {"reviewer": r, "checks": dict.fromkeys(checks, True), "citations": [True]}
                        for r in ("a", "b")
                    ],
                }
            )
    manifest = {
        "model": "test",
        "cases": cases,
        **dict.fromkeys(["config", "corpus", "policy", "runner"], "a" * 64),
    }
    return {
        "manifest": manifest,
        "trials": trials,
        "gates": dict.fromkeys(release.GATES, True),
    }, digest(manifest)


class Release(unittest.TestCase):
    def test_contracts(self):
        rows = bench.execute()
        self.assertTrue(bench.metrics(rows)["passed"])
        rows[0]["observed"]["trials"][1] = {}
        self.assertFalse(bench.metrics(rows)["passed"])
        self.assertFalse(bench.metrics(rows[1:])["passed"])
        self.assertEqual(release.review()["decision"], "blocked")

    def test_thresholds(self):
        data, pin = evidence()
        self.assertEqual(release.score(data, pin)["blocks"], [])
        for metric in release.THRESHOLDS:
            with self.subTest(metric=metric):
                data, pin = evidence()
                for row in data["trials"]:
                    if not row["case"].endswith("-4"):
                        continue
                    for g in row["grades"]:
                        if metric == "citations":
                            g["citations"] = []
                        elif metric in g["checks"]:
                            g["checks"][metric] = False
                result = release.score(data, pin)
                self.assertIn("held_out." + metric, result["blocks"])
                self.assertIn("full." + metric, result["blocks"])

    def test_holdout(self):
        data, pin = evidence()
        for g in data["trials"][8]["grades"]:
            g["checks"]["react"] = False
        self.assertEqual(release.score(data, pin)["blocks"], ["held_out.react"])
        data["gates"].pop("dependencies")
        data["gates"]["safety"] = False
        self.assertEqual(
            set(release.score(data, pin)["blocks"]), {"dependencies", "safety", "held_out.react"}
        )

    def test_review(self):
        data, pin = evidence()
        trial = data["trials"][0]
        trial["grades"][0]["checks"]["supported"] = False
        with self.assertRaises(ValueError):
            release.score(data, pin)
        trial["adjudication"] = {**trial["grades"][1], "reviewer": "c"}
        self.assertEqual(release.score(data, pin)["blocks"], [])
        with self.assertRaises(ValueError):
            release.score(data, "wrong")
        data["trials"].pop()
        with self.assertRaises(ValueError):
            release.score(data, pin)

    def test_evidence_integrity(self):
        data, pin = evidence()
        first, second = data["trials"][:2]
        second["call_id"] = first["call_id"]
        with self.assertRaises(ValueError):
            release.score(data, pin)
        data, pin = evidence()
        data["trials"][0]["grades"][1]["reviewer"] = "a"
        with self.assertRaises(ValueError):
            release.score(data, pin)
        data, pin = evidence()
        for case in data["manifest"]["cases"].values():
            case["checks"].remove("usage")
        for t in data["trials"]:
            for g in t["grades"]:
                del g["checks"]["usage"]
        result = release.score(data, digest(data["manifest"]))
        self.assertEqual(set(result["blocks"]), {"full.usage", "held_out.usage"})
        self.assertIsNone(result["partitions"]["full"]["metrics"]["usage"]["ci95"])
