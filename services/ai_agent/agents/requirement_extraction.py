"""Conservative English requirement candidates from one immutable source block."""

import re
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ..rag.ingest import digest

SKILL = "requirement_extract"
VERSION = "english-modal-v1"
MAX_LENGTH = 16000
MAX_CANDIDATES = 64
MODAL = re.compile(r"\b(shall|must|should)\b(?:\s+(not|never)\b)?", re.I)
EXAMPLE = re.compile(
    r"^(?:examples?|sample|illustration|for example|e\.g\.)[\s.,:\-]|^examples?$", re.I
)
PREFIX = re.compile(r"^(when|while|if|upon|after|before|unless|except when|in case of)\b", re.I)
JOIN = re.compile(r"(?:(?:,\s*)?\b(?:and|or|but)\b|;)\s*", re.I)
EXCEPTION = re.compile(r"\b(?:unless|except(?:\s+when)?|but only if)\b", re.I)
REASON = re.compile(r"\b(?:because|so that|in order to)\b", re.I)
CONDITION = re.compile(r"\b(?:when|upon|if|while|on|after|before|during)\s+\S", re.I)
MEASURE = re.compile(
    r"(?<![\w.])(?:(?:within|at most|at least|less than|more than|"
    r"no more than|no less than|under|over|"
    r"<=|>=|<|>|≤|≥)\s*)?(-?\d+(?:\.\d+)?)\s*"
    r"(milliseconds?|seconds?|minutes?|hours?|days?|ms|µs|us|ns|s|min|h|Hz|kHz|MHz|"
    r"bytes?|KB|MB|GB|KiB|MiB|GiB|km/h|m/s|kg|mm|cm|km|m|°C|%)(?!\w)",
    re.I,
)


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_revision: int = Field(strict=True, ge=1, le=2147483647)
    profile_revision: int = Field(default=0, strict=True, ge=0, le=2147483647)
    after_block: UUID | None = None
    limit: int = Field(default=25, strict=True, ge=1, le=100)


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected_revision: int = Field(strict=True, ge=1, le=2147483646)
    profile_revision: int = Field(default=0, strict=True, ge=0, le=2147483647)
    wording: str = Field(min_length=1, max_length=MAX_LENGTH, pattern=r"^[^\x00]+$")


def fields(body, modal, actor, trigger, leading_exception, flags):
    action = body[modal.end() :].strip().rstrip(".!?")
    result = {
        "actor": actor or None,
        "modality": modal[1].lower(),
        "negation": modal[2],
        "trigger": trigger,
        "exception": leading_exception,
        "condition": None,
        "rationale": None,
        "constraint": None,
        "unit": None,
        "level": None,
        "behavior": None,
    }
    for key, pattern in (("rationale", REASON), ("exception", EXCEPTION), ("condition", CONDITION)):
        match = pattern.search(action)
        if match:
            if result[key]:
                flags.append("multiple_" + key)
            result[key] = action[match.start() :]
            action = action[: match.start()].rstrip(" ,")
    measure = MEASURE.search(action)
    if measure:
        result.update(constraint=measure[0], unit=measure[2])
        if measure.end() == len(action):
            action = action[: measure.start()].rstrip(" ,")
        elif MEASURE.search(action, measure.end()):
            flags.append("multiple_measures")
    verb, *obj = action.split(maxsplit=1) or [None]
    if not verb:
        flags.append("unknown_action")
    result.update(action=verb, object=obj[0] if obj else None)
    return result


def sentence(text, start, end):
    """Offsets refer to Unicode code points in the untouched Phase 05 block."""
    original = text[start:end]
    modals = list(MODAL.finditer(original))
    if not modals or EXAMPLE.match(original):
        return []
    if len(modals) > MAX_CANDIDATES:
        raise OverflowError
    prefix = original[: modals[0].start()]
    trigger = leading_exception = None
    actor_start = 0
    flags = []
    if PREFIX.match(prefix):
        if "," in prefix:
            actor_start = prefix.index(",") + 1
            if EXCEPTION.match(prefix):
                leading_exception = prefix[: actor_start - 1]
            else:
                trigger = prefix[: actor_start - 1]
        else:
            actor_start = len(prefix)
            flags.append("trigger_scope")
    actor = prefix[actor_start:].strip()
    shared_end = len(prefix.rstrip())
    clauses = []
    left = modals[0].start()
    for prior, following in zip(modals, modals[1:]):
        between = original[prior.end() : following.start()]
        joins = list(JOIN.finditer(between))
        if not joins or joins[-1].group().strip(" ,").lower() == "or":
            flags.append("uncertain_split")
            clauses = []
            break
        join = joins[-1]
        clauses.append((left, prior.end() + join.start(), actor, shared_end))
        explicit = between[join.end() :].strip()
        if explicit:
            actor = explicit
            shared_end = actor_start
            left = prior.end() + join.end()
        else:
            if shared_end == actor_start and actor:
                flags.append("uncertain_split")
                clauses = []
                break
            left = following.start()
    if not clauses:
        left = modals[0].start()
        actor = prefix[actor_start:].strip()
        shared_end = len(prefix.rstrip())
    clauses.append((left, len(original), actor, shared_end))
    if len(clauses) > 1 and EXCEPTION.search(original, modals[0].end()):
        flags.append("exception_scope")
    candidates = []
    for a, b, subject, shared in clauses:
        spans = []

        def span(role, i, j):
            value = original[i:j]
            if not value.strip():
                return
            lo = start + i + len(value) - len(value.lstrip())
            hi = start + i + len(value.rstrip())
            spans.append(
                {"role": role, "start": lo, "end": hi, "sha256": digest(text[lo:hi].encode())}
            )

        span("context", 0, shared)
        span("clause", a, b)
        body = original[a:b]
        modal = MODAL.search(body)
        review = flags.copy()
        if not subject:
            review.append("unknown_actor")
        if JOIN.search(body[modal.end() :]):
            review.append("uncertain_split")
        if not body[modal.end() :].strip(" .!?"):
            review.append("unknown_action")
        values = fields(body, modal, subject, trigger, leading_exception, review)
        wording = " ".join(text[s["start"] : s["end"]] for s in spans)
        candidates.append(
            {
                "wording": wording,
                "fields": values,
                "flags": sorted(set(review)),
                "spans": spans,
                "sentence_start": start,
                "sentence_end": end,
                "sentence_sha256": digest(original.encode()),
            }
        )
    return candidates


def extract(block):
    text = block["wording"]
    if block["status"] != "read":
        return block["status"], []
    if len(text) > MAX_LENGTH:
        return "too_long", []
    if any(EXAMPLE.match(h) for h in block["locator"].get("headings", [])):
        return "example", []
    if EXAMPLE.match(text.lstrip()):
        return "example", []
    if re.match(r"^ {0,3}#{1,6}\s", text):
        return "context", []
    drafts = []
    example = False
    start = 0
    for boundary in re.finditer(r"(?<=[.!?])(?<!e\.g\.)\s+|\n+|\Z", text, re.I):
        part = text[start : boundary.start()]
        lo = start + len(part) - len(part.lstrip())
        hi = start + len(part.rstrip())
        if hi > lo:
            example = example or bool(EXAMPLE.match(text[lo:hi]))
            try:
                drafts.extend(sentence(text, lo, hi))
            except OverflowError:
                return "too_many_clauses", []
        start = boundary.end()
        if len(drafts) > MAX_CANDIDATES:
            return "too_many_clauses", []
    return ("candidate" if drafts else "example" if example else "context"), drafts
