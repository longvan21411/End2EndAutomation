"""Versioned deterministic requirement quality checks and duplicate detection."""

import re

from pydantic import BaseModel, ConfigDict, Field

from ..rag.ingest import digest
from . import requirement_classification as norm_rules

AMBIGUITY_SKILL = "ambiguity_detection"
COMPLETENESS_SKILL = "completeness_analysis"
DUPLICATE_SKILL = "duplicate_detection"
TESTABILITY_SKILL = "testability_analysis"
SKILLS = {AMBIGUITY_SKILL, COMPLETENESS_SKILL, DUPLICATE_SKILL, TESTABILITY_SKILL}
VERSION = "quality-v1"

_VAGUE_TERMS = re.compile(
    r"\b(?:quickly|fast|rapidly|adequate(?:ly)?|sufficient(?:ly)?|appropriate(?:ly)?|"
    r"reasonable|reasonably|timely|seamless(?:ly)?|robust(?:ly)?|scalable|efficient(?:ly)?|"
    r"minimal(?:ly)?|maximize|as\s+needed|if\s+possible|etc\.?|and/or)\b",
    re.I,
)

_UNTESTABLE_TERMS = re.compile(
    r"\b(?:easy\s+to\s+use|user[- ]friendly|intuitive(?:ly)?|cleanly|gracefully|"
    r"properly|effectively|satisfactory|pleasant|high\s+quality|seamlessly)\b",
    re.I,
)

_UNBOUNDED_THRESHOLD = re.compile(
    r"\b(?:a\s+short\s+time|many\s+requests|large\s+files?|soon|faster|slower|"
    r"higher|lower|better)\b",
    re.I,
)

_PRONOUN_SUBJECT = re.compile(
    r"^\s*(?:(?:it|this|that|they)\s+)?(?:shall|must|should)\b",
    re.I,
)

_PASSIVE_START = re.compile(
    r"^\s*(?:[A-Z]?[a-z]+\s+){1,4}(?:shall|must|should)\s+be\s+[a-z]+(?:ed|en)\b",
    re.I,
)

_CONDITIONAL_ACTION = re.compile(
    r"\b(?:retry|failover|fallback|alert|recover|escalate|reject|timeout)\b",
    re.I,
)
_CONDITION_MARKER = re.compile(
    r"\b(?:when|if|upon|unless|until|while|after|before|on\s+(?:error|failure|timeout|reconnect))\b",
    re.I,
)

_STOPWORDS = {
    "a",
    "an",
    "the",
    "shall",
    "must",
    "should",
    "to",
    "of",
    "in",
    "on",
    "for",
    "with",
    "by",
    "at",
    "from",
    "and",
    "or",
    "is",
    "be",
}

_SYNONYMS = {
    "retain": "keep",
    "store": "keep",
    "save": "keep",
    "persist": "keep",
    "send": "transmit",
    "reply": "respond",
    "return": "respond",
    "user": "actor",
    "operator": "actor",
    "rapidly": "quickly",
    "system": "system",
    "server": "server",
    "drafts": "draft",
    "requests": "request",
    "errors": "error",
    "failures": "failure",
}


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile_revision: int = Field(default=0, strict=True, ge=0, le=2147483647)
    checks: list[str] | None = Field(default=None, min_length=1, max_length=4)


class DismissRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected_revision: int = Field(strict=True, ge=1, le=2147483647)
    profile_revision: int = Field(default=0, strict=True, ge=0, le=2147483647)
    expected_related_revision: int | None = Field(default=None, strict=True, ge=1, le=2147483647)
    reason: str = Field(min_length=1, max_length=500, pattern=r"^[^\x00]+$")


def _fingerprint(rid, revision, skill, rule_id, start, end, related_id=None):
    raw = f"{rid}:{revision}:{skill}:{rule_id}:{start}:{end}:{related_id or ''}"
    return digest(raw.encode())


def _comparison(wording: str):
    constraints = []
    for c in norm_rules.normalize(wording)["constraints"]:
        constraints.append(
            (
                c["operator"],
                c["normalized_value"] or c["value"],
                c["normalized_unit"] or c["unit"].lower(),
            )
        )
        wording = wording.replace(c["original"], " ", 1)
    # Preserve standalone counts and negation even in otherwise identical clauses.
    numbers = re.findall(r"-?\d+(?:\.\d+)?", wording)
    words = re.findall(r"[a-z0-9]+", wording.lower())
    tokens = {_SYNONYMS.get(w, w) for w in words if w not in _STOPWORDS}
    return tokens, (constraints, numbers, tokens & {"not", "never", "no", "without"})


def analyze_single(rid: str, revision: int, wording: str, checks: set[str]) -> list[dict]:
    """Run deterministic single-requirement quality checks without inventing thresholds."""
    findings = []
    evidence_sha = digest(wording.encode())

    if AMBIGUITY_SKILL in checks:
        for match in _VAGUE_TERMS.finditer(wording):
            term = match.group(0)
            findings.append(
                {
                    "skill": AMBIGUITY_SKILL,
                    "rule_id": "vague_term",
                    "rule_version": VERSION,
                    "fingerprint": _fingerprint(
                        rid, revision, AMBIGUITY_SKILL, "vague_term", match.start(), match.end()
                    ),
                    "span_start": match.start(),
                    "span_end": match.end(),
                    "span_text": term,
                    "missing_field": None,
                    "related_requirement_id": None,
                    "related_revision": None,
                    "severity": "warning",
                    "rationale": f"Vague term '{term}' lacks a measurable definition.",
                    "suggested_fix": (
                        f"Replace '{term}' with a specific operation, threshold, and condition."
                    ),
                    "evidence_sha256": evidence_sha,
                }
            )

    if COMPLETENESS_SKILL in checks:
        if _PRONOUN_SUBJECT.search(wording) or _PASSIVE_START.search(wording):
            findings.append(
                {
                    "skill": COMPLETENESS_SKILL,
                    "rule_id": "missing_actor",
                    "rule_version": VERSION,
                    "fingerprint": _fingerprint(
                        rid, revision, COMPLETENESS_SKILL, "missing_actor", 0, 0
                    ),
                    "span_start": None,
                    "span_end": None,
                    "span_text": None,
                    "missing_field": "actor",
                    "related_requirement_id": None,
                    "related_revision": None,
                    "severity": "blocking",
                    "rationale": "Responsible actor is missing or uses an unattributed pronoun.",
                    "suggested_fix": "Name the responsible system component or user role.",
                    "evidence_sha256": evidence_sha,
                }
            )
        if _CONDITIONAL_ACTION.search(wording) and not _CONDITION_MARKER.search(wording):
            findings.append(
                {
                    "skill": COMPLETENESS_SKILL,
                    "rule_id": "missing_condition",
                    "rule_version": VERSION,
                    "fingerprint": _fingerprint(
                        rid, revision, COMPLETENESS_SKILL, "missing_condition", 0, 0
                    ),
                    "span_start": None,
                    "span_end": None,
                    "span_text": None,
                    "missing_field": "condition",
                    "related_requirement_id": None,
                    "related_revision": None,
                    "severity": "warning",
                    "rationale": "Recovery or fallback action lacks a trigger condition.",
                    "suggested_fix": "Specify when or under what failure condition this occurs.",
                    "evidence_sha256": evidence_sha,
                }
            )
        for match in _UNBOUNDED_THRESHOLD.finditer(wording):
            term = match.group(0)
            findings.append(
                {
                    "skill": COMPLETENESS_SKILL,
                    "rule_id": "unbounded_threshold",
                    "rule_version": VERSION,
                    "fingerprint": _fingerprint(
                        rid,
                        revision,
                        COMPLETENESS_SKILL,
                        "unbounded_threshold",
                        match.start(),
                        match.end(),
                    ),
                    "span_start": match.start(),
                    "span_end": match.end(),
                    "span_text": term,
                    "missing_field": "threshold",
                    "related_requirement_id": None,
                    "related_revision": None,
                    "severity": "warning",
                    "rationale": f"Unbounded quantity '{term}' leaves the threshold unknown.",
                    "suggested_fix": "Supply an explicit numeric threshold and unit.",
                    "evidence_sha256": evidence_sha,
                }
            )

    if TESTABILITY_SKILL in checks:
        for match in _UNTESTABLE_TERMS.finditer(wording):
            term = match.group(0)
            findings.append(
                {
                    "skill": TESTABILITY_SKILL,
                    "rule_id": "untestable_outcome",
                    "rule_version": VERSION,
                    "fingerprint": _fingerprint(
                        rid,
                        revision,
                        TESTABILITY_SKILL,
                        "untestable_outcome",
                        match.start(),
                        match.end(),
                    ),
                    "span_start": match.start(),
                    "span_end": match.end(),
                    "span_text": term,
                    "missing_field": None,
                    "related_requirement_id": None,
                    "related_revision": None,
                    "severity": "warning",
                    "rationale": f"Outcome '{term}' is not objectively observable or testable.",
                    "suggested_fix": "Specify an observable pass/fail criterion or metric.",
                    "evidence_sha256": evidence_sha,
                }
            )

    return findings


def detect_duplicates(target: dict, peers: list[dict]) -> list[dict]:
    """Find exact or paraphrased duplicate candidates without flagging distinct thresholds."""
    findings = []
    rid = str(target["requirement_id"])
    rev = target["revision"]
    wording = target["wording"]
    target_norm = re.sub(r"\s+", " ", wording.strip().lower())
    target_tokens, target_constraints = _comparison(wording)

    for peer in peers:
        peer_id = str(peer["requirement_id"])
        if peer_id == rid:
            continue
        peer_rev = peer["revision"]
        peer_wording = peer["wording"]
        peer_norm = re.sub(r"\s+", " ", peer_wording.strip().lower())
        peer_tokens, peer_constraints = _comparison(peer_wording)

        # Distinct numeric thresholds/operators/units are not duplicates.
        if target_constraints != peer_constraints:
            continue

        evidence_sha = digest(f"{peer_rev}:{wording}\n---\n{peer_wording}".encode())
        if target_norm == peer_norm:
            rule_id = "exact_duplicate"
            rationale = f"Exact duplicate wording of {peer['requirement_key']}."
        else:
            union = target_tokens | peer_tokens
            similarity = len(target_tokens & peer_tokens) / len(union) if union else 0.0
            if similarity < 0.70:
                continue
            rule_id = "paraphrase_duplicate"
            rationale = f"High token overlap ({similarity:.0%}) with {peer['requirement_key']}."

        findings.append(
            {
                "skill": DUPLICATE_SKILL,
                "rule_id": rule_id,
                "rule_version": VERSION,
                "fingerprint": _fingerprint(
                    rid, rev, DUPLICATE_SKILL, rule_id, 0, len(wording), peer_id
                ),
                "span_start": 0,
                "span_end": len(wording),
                "span_text": wording,
                "missing_field": None,
                "related_requirement_id": peer_id,
                "related_revision": peer_rev,
                "severity": "info",
                "rationale": rationale,
                "suggested_fix": (
                    "Review both requirements together; do not merge without human approval."
                ),
                "evidence_sha256": evidence_sha,
            }
        )
    return findings
