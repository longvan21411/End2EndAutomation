"""Deterministic requirement classification and unit/operator normalization."""

import re
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

CLASSIFY_SKILL = "requirement_classify"
NORMALIZE_SKILL = "requirement_normalize"
SKILLS = {CLASSIFY_SKILL, NORMALIZE_SKILL}
VERSION = "classify-norm-v1"

LEVELS = ("business", "stakeholder", "system", "software", "unknown")
ATTRIBUTES = (
    "functional",
    "performance",
    "security",
    "reliability",
    "usability",
    "availability",
    "maintainability",
    "compatibility",
    "safety",
    "unknown",
)

_LEVEL_PATTERNS = (
    (
        "business",
        re.compile(
            r"\b(?:business|organization|enterprise|revenue|billing|sla|contract|"
            r"regulatory|compliance|policy|market|tenant)\b",
            re.I,
        ),
    ),
    (
        "stakeholder",
        re.compile(
            r"\b(?:users?|operators?|administrators?|admins?|reviewers?|customers?|"
            r"stakeholders?|authors?|approvers?|clients?\s+user)\b",
            re.I,
        ),
    ),
    (
        "system",
        re.compile(
            r"\b(?:system|platform|service|server|client|database|network|"
            r"component|endpoint|api|gateway|queue)\b",
            re.I,
        ),
    ),
    (
        "software",
        re.compile(
            r"\b(?:software|module|function|handler|schema|parser|validator|"
            r"validation|ui|screen|button|field|log\s+entry|payload|endpoint\s+handler)\b",
            re.I,
        ),
    ),
)

_ATTR_PATTERNS = (
    (
        "performance",
        re.compile(
            r"\b(?:latency|response\s+time|throughput|within|at\s+most|less\s+than|"
            r"no\s+more\s+than|under|ms|milliseconds?|seconds?|req/s|rps|throughput|"
            r"memory|cpu|bandwidth)\b",
            re.I,
        ),
    ),
    (
        "security",
        re.compile(
            r"\b(?:encrypt\w*|authenticat\w*|authoriz\w*|permission\w*|credential\w*|"
            r"token\w*|audit\s+log|access\s+control|tls|https|role|deny|forbid)\b",
            re.I,
        ),
    ),
    (
        "reliability",
        re.compile(
            r"\b(?:retry|retries|recover\w*|failover|idempoten\w*|durable|durability|"
            r"persist\w*|fault|checksum|rollback|atomic\w*)\b",
            re.I,
        ),
    ),
    (
        "availability",
        re.compile(r"\b(?:uptime|availability|available|downtime|sla)\b", re.I),
    ),
    (
        "usability",
        re.compile(r"\b(?:accessible|accessibility|keyboard|focus|screen\s+reader|wcag)\b", re.I),
    ),
    (
        "maintainability",
        re.compile(r"\b(?:modular|configur\w*|extensib\w*|auditab\w*|traceab\w*)\b", re.I),
    ),
    (
        "compatibility",
        re.compile(r"\b(?:compatible|compatibility|utf-8|json|markdown|docx|xlsx|pdf)\b", re.I),
    ),
    (
        "safety",
        re.compile(r"\b(?:safety|hazard|emergency|shutdown|interlock)\b", re.I),
    ),
    (
        "functional",
        re.compile(
            r"\b(?:retain|store|save|send|return|display|export|import|validate|reject|"
            r"accept|create|update|delete|notify|record|generate|classify|normalize|"
            r"extract|sync|synchronize|process|submit|list|filter|search)\b",
            re.I,
        ),
    ),
)

_AMBIGUOUS_SUBJECT = re.compile(
    r"^\s*(?:it|this|that|they|the\s+entity)\s+(?:shall|must|should)\b", re.I
)

_OPERATORS = (
    (
        "le",
        re.compile(
            r"^(?:<=|≤|at\s+most|no\s+more\s+than|not\s+exceed(?:ing)?|within|up\s+to)$", re.I
        ),
    ),
    ("lt", re.compile(r"^(?:<|less\s+than|under|below|fewer\s+than)$", re.I)),
    ("ge", re.compile(r"^(?:>=|≥|at\s+least|no\s+less\s+than|minimum(?:\s+of)?)$", re.I)),
    ("gt", re.compile(r"^(?:>|greater\s+than|more\s+than|above|over)$", re.I)),
    ("eq", re.compile(r"^(?:=|==|equal\s+to|exactly)$", re.I)),
)

_MEASURE_EXPR = re.compile(
    r"(?<![\w.])"
    r"(?:(at\s+most|at\s+least|less\s+than|more\s+than|greater\s+than|"
    r"no\s+more\s+than|no\s+less\s+than|not\s+exceed(?:ing)?|fewer\s+than|"
    r"equal\s+to|within|up\s+to|under|below|above|over|minimum(?:\s+of)?|exactly|"
    r"<=|>=|==|<|>|≤|≥|=)\s*)?"
    r"(-?\d+(?:\.\d+)?)\s*"
    r"([a-zA-Zµ°%][a-zA-Z0-9_/%µ°.-]*)",
    re.I,
)

_UNIT_CONVERSIONS = {
    "ms": ("ms", Decimal("1")),
    "millisecond": ("ms", Decimal("1")),
    "milliseconds": ("ms", Decimal("1")),
    "s": ("ms", Decimal("1000")),
    "sec": ("ms", Decimal("1000")),
    "secs": ("ms", Decimal("1000")),
    "second": ("ms", Decimal("1000")),
    "seconds": ("ms", Decimal("1000")),
    "min": ("ms", Decimal("60000")),
    "mins": ("ms", Decimal("60000")),
    "minute": ("ms", Decimal("60000")),
    "minutes": ("ms", Decimal("60000")),
    "h": ("ms", Decimal("3600000")),
    "hr": ("ms", Decimal("3600000")),
    "hrs": ("ms", Decimal("3600000")),
    "hour": ("ms", Decimal("3600000")),
    "hours": ("ms", Decimal("3600000")),
    "b": ("bytes", Decimal("1")),
    "byte": ("bytes", Decimal("1")),
    "bytes": ("bytes", Decimal("1")),
    "kb": ("bytes", Decimal("1000")),
    "kilobyte": ("bytes", Decimal("1000")),
    "kilobytes": ("bytes", Decimal("1000")),
    "kib": ("bytes", Decimal("1024")),
    "mb": ("bytes", Decimal("1000000")),
    "megabyte": ("bytes", Decimal("1000000")),
    "megabytes": ("bytes", Decimal("1000000")),
    "mib": ("bytes", Decimal("1048576")),
    "gb": ("bytes", Decimal("1000000000")),
    "gigabyte": ("bytes", Decimal("1000000000")),
    "gigabytes": ("bytes", Decimal("1000000000")),
    "gib": ("bytes", Decimal("1073741824")),
    "req/s": ("req/s", Decimal("1")),
    "rps": ("req/s", Decimal("1")),
    "req/min": ("req/s", Decimal("1") / Decimal("60")),
    "%": ("%", Decimal("1")),
    "percent": ("%", Decimal("1")),
}

_NON_UNIT_WORDS = {
    "times",
    "items",
    "records",
    "drafts",
    "blocks",
    "users",
    "days",
    "attempts",
    "retries",
    "characters",
    "chars",
    "lines",
    "pages",
    "rows",
    "cells",
    "columns",
    "files",
    "or",
    "and",
    "to",
}


class ActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile_revision: int = Field(default=0, strict=True, ge=0, le=2147483647)
    revision: int | None = Field(default=None, strict=True, ge=1, le=2147483647)


class ConstraintOverride(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    original: str = Field(min_length=1, max_length=256)
    operator: str | None = Field(default=None, pattern=r"^(lt|le|gt|ge|eq)$")
    value: float | int
    unit: str = Field(min_length=1, max_length=64)
    normalized_value: float | int | None = None
    normalized_unit: str | None = Field(default=None, max_length=32)
    status: str = Field(default="normalized", pattern=r"^(normalized|unsupported_unit)$")


class OverrideRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected_revision: int = Field(strict=True, ge=1, le=2147483647)
    profile_revision: int = Field(default=0, strict=True, ge=0, le=2147483647)
    levels: list[str] | None = Field(default=None, min_length=1, max_length=5)
    attributes: list[str] | None = Field(default=None, min_length=1, max_length=10)
    constraints: list[ConstraintOverride] | None = Field(default=None, max_length=32)
    reason: str = Field(min_length=1, max_length=500, pattern=r"^[^\x00]+$")

    @model_validator(mode="after")
    def validate_axes(self):
        if self.levels is None and self.attributes is None and self.constraints is None:
            raise ValueError("Supply levels, attributes or constraints to override.")
        for axis, allowed, values in (
            ("levels", LEVELS, self.levels),
            ("attributes", ATTRIBUTES, self.attributes),
        ):
            if values is None:
                continue
            deduped = list(dict.fromkeys(values))
            if len(deduped) != len(values):
                raise ValueError(f"Duplicate labels in {axis}.")
            for item in deduped:
                if item not in allowed:
                    raise ValueError(f"Unsupported {axis} label: {item}.")
            if "unknown" in deduped and len(deduped) > 1:
                raise ValueError(f"Conflicting labels in {axis}: unknown cannot be combined.")
        return self


def _canonical_number(value: Decimal):
    normalized = value.normalize()
    if normalized == normalized.to_integral_value():
        return int(normalized)
    return float(round(normalized, 6))


def _operator_code(raw: str | None) -> str | None:
    if not raw:
        return None
    text = re.sub(r"\s+", " ", raw.strip())
    for code, pattern in _OPERATORS:
        if pattern.match(text):
            return code
    return None


def classify(wording: str) -> dict:
    """Classify scope levels and behavior/quality attributes independently."""
    levels = [name for name, pat in _LEVEL_PATTERNS if pat.search(wording)]
    flags = []
    if _AMBIGUOUS_SUBJECT.search(wording) and not levels:
        flags.append("ambiguous_level")
    if not levels:
        levels = ["unknown"]
        level_rationale = "No unambiguous scope level indicator matched."
    else:
        level_rationale = "Matched scope indicators: " + ", ".join(levels) + "."

    attributes = [name for name, pat in _ATTR_PATTERNS if pat.search(wording)]
    if not attributes:
        attributes = ["unknown"]
        attr_rationale = "No functional or quality attribute indicator matched."
    else:
        attr_rationale = "Matched attribute indicators: " + ", ".join(attributes) + "."

    return {
        "levels": levels,
        "attributes": attributes,
        "flags": flags,
        "rationale": {
            "level": level_rationale,
            "attribute": attr_rationale,
        },
        "rule_version": VERSION,
    }


def normalize(wording: str) -> dict:
    """Normalize numeric constraints and boundary operators without mutating wording."""
    constraints = []
    flags = []
    for match in _MEASURE_EXPR.finditer(wording):
        op_raw, num_raw, unit_raw = match.group(1), match.group(2), match.group(3).rstrip(".,;:")
        unit_key = unit_raw.lower()
        if not op_raw and unit_key in _NON_UNIT_WORDS:
            continue
        op = _operator_code(op_raw)
        num = Decimal(num_raw)
        conversion = _UNIT_CONVERSIONS.get(unit_key)
        if conversion:
            base_unit, factor = conversion
            constraints.append(
                {
                    "original": match.group(0).rstrip(".,;:"),
                    "operator": op,
                    "value": _canonical_number(num),
                    "unit": unit_raw,
                    "normalized_value": _canonical_number(num * factor),
                    "normalized_unit": base_unit,
                    "status": "normalized",
                }
            )
        else:
            if "unsupported_unit" not in flags:
                flags.append("unsupported_unit")
            constraints.append(
                {
                    "original": match.group(0).rstrip(".,;:"),
                    "operator": op,
                    "value": _canonical_number(num),
                    "unit": unit_raw,
                    "normalized_value": None,
                    "normalized_unit": None,
                    "status": "unsupported_unit",
                }
            )
    rationale = (
        f"Normalized {len(constraints)} constraint(s)."
        if constraints
        else "No measurable constraints found."
    )
    return {
        "wording": wording,
        "constraints": constraints,
        "flags": flags,
        "rationale": rationale,
        "rule_version": VERSION,
    }
