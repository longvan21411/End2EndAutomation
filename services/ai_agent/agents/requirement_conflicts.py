"""Bounded comparisons of explicitly selected English requirement revisions."""

import re
from decimal import Decimal
from itertools import combinations
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .requirement_classification import normalize
from .requirement_extraction import MODAL, PREFIX
from .requirement_profile import Description, Revision

SKILLS = ("consistency_check", "conflict_detection", "dependency_analysis", "gap_analysis")
VERSION = "consistency-v1"
PLACEHOLDER = re.compile(r"\b(?:TBD|TBC|unknown|unspecified|to be determined)\b|\?+|_{2,}", re.I)


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    profile_revision: int = Field(default=0, strict=True, ge=0, le=2147483647)


class Pin(BaseModel):
    model_config = ConfigDict(extra="forbid")
    requirement_id: UUID
    revision: Revision


class Selection(Request):
    members: list[Pin] = Field(min_length=1, max_length=32)

    @model_validator(mode="after")
    def distinct(self):
        if len({p.requirement_id for p in self.members}) != len(self.members):
            raise ValueError("Select one version per requirement")
        return self


class Edge(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    source: UUID
    target: UUID
    relation: Literal["requires", "precedes"]
    rationale: Description


class Analysis(Selection):
    edges: list[Edge] = Field(default_factory=list, max_length=96)
    comparison_limit: int = Field(default=496, strict=True, ge=1, le=496)
    traversal_limit: int = Field(default=96, strict=True, ge=1, le=96)

    @model_validator(mode="after")
    def endpoints(self):
        ids = {p.requirement_id for p in self.members}
        if any(e.source not in ids or e.target not in ids for e in self.edges):
            raise ValueError("Use selected endpoints")
        return self


def parse(text):
    text = " ".join(text.casefold().strip(". ").split())
    modal = MODAL.search(text)
    if not modal:
        return None
    actor = text[: modal.start()].strip()
    trigger = ""
    if PREFIX.match(actor) and "," in actor:
        trigger, actor = actor.split(",", 1)
    action = text[modal.end() :].strip()
    tail = re.search(r"\b(?:when|while|if|unless|during|in \w+ mode|except)\b", action)
    if tail:
        trigger = (trigger + " " + action[tail.start() :]).strip()
        action = action[: tail.start()].strip()
    bounds = normalize(action)["constraints"]
    state = re.search(r"\b(enabled|disabled|enable|disable|on|off)\b", action)
    negative = bool(modal[2])
    if bounds:
        for c in bounds:
            action = action.replace(c["original"], "#", 1)
    elif state:
        negative ^= state[0] in {"disabled", "disable", "off"}
        action = action[: state.start()] + "#state" + action[state.end() :]
    return {
        "actor": actor.strip(),
        "trigger": trigger,
        "action": action,
        "bounds": bounds,
        "negative": negative,
        "advisory": modal[1] == "should",
    }


def disjoint(a, b):
    lower, upper = [], []
    for c in (a, b):
        value = Decimal(c["normalized_value"])
        op = c["operator"]
        if op in ("gt", "ge", "eq"):
            lower.append((value, op == "gt"))
        if op in ("lt", "le", "eq"):
            upper.append((value, op == "lt"))
    return any(x > y or (x == y and (strict or other)) for x, strict in lower for y, other in upper)


def compare(a, b):
    if not a or not b or a["actor"] != b["actor"] or a["action"] != b["action"]:
        return
    if a["trigger"] != b["trigger"]:
        modes = [re.search(r"\b(\w+) mode\b", x["trigger"]) for x in (a, b)]
        if all(modes) and modes[0][1] != modes[1][1]:
            return
        return "possible", "Trigger overlap is unknown."
    if not a["actor"] or a["advisory"] or b["advisory"]:
        return "possible", "Check scope and obligation strength."
    if a["bounds"]:
        if any(len(x["bounds"]) != 1 or x["negative"] for x in (a, b)):
            return "possible", "Compound or negated ranges require review."
        x, y = a["bounds"][0], b["bounds"][0]
        if (
            not x["normalized_unit"]
            or x["normalized_unit"] != y["normalized_unit"]
            or not (x["operator"] and y["operator"])
        ):
            return "possible", "Units or operators cannot be aligned."
        if disjoint(x, y):
            return "confirmed", "No common value satisfies both bounds under the same trigger."
    elif a["negative"] != b["negative"]:
        return "confirmed", "Opposite obligations apply to the same actor, action and trigger."


def cycles(ids, edges):
    graph = {rid: [] for rid in ids}
    for edge in edges:
        a, b = str(edge.source), str(edge.target)
        if edge.relation == "requires":
            a, b = b, a
        graph[a].append(b)
    done = set()
    path = []
    found = []

    def visit(node):
        if node in path:
            found.append(path[path.index(node) :] + [node])
            return
        if node not in done:
            path.append(node)
            for child in graph[node]:
                visit(child)
            path.pop()
            done.add(node)

    for node in ids:
        visit(node)
    return found


def report(rows, policy, payload):
    parsed = {r["requirement_id"]: parse(r["wording"]) for r in rows}
    gaps = []
    if not policy:
        gaps.append("no_profile")
    if any(not p for p in parsed.values()) or any(r["partial"] for r in rows):
        gaps.append("missing_evidence")
    issues = {"confirmed": [], "possible": []}
    for i, (left, right) in enumerate(combinations(parsed, 2)):
        if i >= payload.comparison_limit:
            gaps.append("comparison_limit")
            break
        result = compare(parsed[left], parsed[right])
        if result:
            kind, why = result
            issues[kind].append(
                {
                    "left": left,
                    "right": right,
                    "rule": "obligation_overlap",
                    "severity": "blocking" if kind == "confirmed" else "warning",
                    "rationale": why,
                    "suggested_fix": "Clarify applicability or reconcile the two obligations.",
                }
            )
    edges = payload.edges[: payload.traversal_limit]
    if len(edges) < len(payload.edges):
        gaps.append("traversal_limit")
    topics = []
    for topic in policy.get("mandatory_fields", []):

        def covered(p, text):
            field = topic.casefold()
            if field in ("actor", "condition", "trigger", "outcome", "threshold"):
                key = {"condition": "trigger", "threshold": "bounds", "outcome": "action"}.get(
                    field, field
                )
                return p and p[key]
            return re.search(r"(?<!\w)" + re.escape(field) + r"(?!\w)", text.casefold())

        if not any(covered(parsed[r["requirement_id"]], r["wording"]) for r in rows):
            topics.append(
                {
                    "topic": topic,
                    "owner": policy["decision_owner"],
                    "status": "unknown" if gaps else "absent_from_selection",
                    "rationale": "Required profile topic lacks evidence in the selection.",
                    "suggested_fix": "Supply evidence or request clarification.",
                    "severity": "blocking",
                }
            )
    return dict(
        version=VERSION,
        **issues,
        gaps=gaps,
        partial=bool(gaps),
        topics=topics,
        edges=[e.model_dump(mode="json") for e in edges],
        cycles=cycles(parsed, edges),
    )
