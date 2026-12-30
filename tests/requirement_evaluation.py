"""Frozen synthetic v1 diagnostic. Independent release validation remains separate."""

import json
from collections import Counter
from statistics import mean
from time import perf_counter

from services.ai_agent.agents import requirement_classification as classification
from services.ai_agent.agents import requirement_extraction as extraction
from services.ai_agent.agents import requirement_quality as quality
from services.ai_agent.rag import requirement_parser
from tests.test_requirement_sources import CLAUSE, examples

POSITIONS = {"txt": [1], "md": [2], "pdf": [0, 2], "docx": [1], "xlsx": [0], "json": [0]}
TAGS = [
    (
        "When the user submits a search, the system shall return matching results "
        "in at most 500 ms.",
        {"stakeholder", "system", "performance", "functional"},
    ),
    ("It shall handle items.", {"unknown"}),
]
FINDINGS = [
    ("The system shall respond quickly.", quality.AMBIGUITY_SKILL, "vague_term"),
    ("Drafts shall be retained.", quality.COMPLETENESS_SKILL, "missing_actor"),
    ("The client shall retry synchronization.", quality.COMPLETENESS_SKILL, "missing_condition"),
    (
        "The system shall process within a short time.",
        quality.COMPLETENESS_SKILL,
        "unbounded_threshold",
    ),
    ("The interface shall be easy to use.", quality.TESTABILITY_SKILL, "untestable_outcome"),
    ("The system shall respond within 200 ms.", None, None),
]


def scores(expected, actual):
    hits = sum((Counter(expected) & Counter(actual)).values())
    return {
        "expected": len(expected),
        "predicted": len(actual),
        "matched": hits,
        "precision": hits / len(actual) if actual else None,
        "recall": hits / len(expected) if expected else None,
        "f1": 2 * hits / (len(expected) + len(actual)) if expected or actual else None,
    }


def by_label(expected, actual):
    return {
        label: scores([i for i, t in expected if t == label], [i for i, t in actual if t == label])
        for label in sorted({t for i, t in expected + actual})
    }


def evaluate():
    formats = {}
    inputs = examples()
    for kind, positions in POSITIONS.items():
        expected = [(i, 0, len(CLAUSE), CLAUSE) for i in positions]
        actual = []
        for i, b in enumerate(requirement_parser.parse(kind, inputs[kind])):
            _, drafts = extraction.extract({**b, "wording": b["text"]})
            for d in drafts:
                actual.append((i, d["spans"][0]["start"], d["spans"][-1]["end"], d["wording"]))
        formats[kind] = scores(expected, actual)
    expected = []
    actual = []
    for i, (text, labels) in enumerate(TAGS):
        prediction = classification.classify(text)
        expected.extend((i, t) for t in labels)
        actual.extend((i, t) for t in set(prediction["levels"] + prediction["attributes"]))
    tags = by_label(expected, actual)
    expected = []
    actual = []
    for i, (text, skill, label) in enumerate(FINDINGS):
        if label:
            expected.append((i, label))
        checks = {skill} if skill else quality.SKILLS - {quality.DUPLICATE_SKILL}
        actual.extend((i, f["rule_id"]) for f in quality.analyze_single("fixture", 1, text, checks))
    return {
        "formats": formats,
        "tags": tags,
        "macro_f1": mean(v["f1"] for k, v in tags.items() if k != "unknown"),
        "quality": by_label(expected, actual),
    }


if __name__ == "__main__":
    times = []
    for _ in range(20):
        start = perf_counter()
        result = evaluate()
        times.append((perf_counter() - start) * 1000)
    print(json.dumps({**result, "p95_ms": sorted(times)[18]}, indent=2))
