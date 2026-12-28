"""Validated node boundaries. Only the state patch is written to LangGraph."""

from typing import Literal, NotRequired

from pydantic import BaseModel, ConfigDict, Field, model_validator
from typing_extensions import TypedDict

from .domains import SPECIALISTS
from .system.api import PROBES

Task = Literal["research", "api", "lookup"]


class Assignment(TypedDict):
    tasks: list[Task]
    probes: NotRequired[list[str]]
    lookup: NotRequired[list[str | dict[str, int]] | None]


class Candidate(TypedDict):
    citation: dict
    digest: str


class ResearchResult(TypedDict):
    source: str
    searches: list[dict]
    candidates: list[Candidate]


class Call(TypedDict):
    name: str
    call_id: str
    status: str
    result: object


class State(TypedDict, total=False):
    owner_id: str
    session_id: str
    sequence: int
    plan: Literal["approval", "tools", "retrieval", "team", "specialist"]
    specialist: str
    team: Assignment
    research_result: ResearchResult
    api_calls: list[Call]
    lookup_call: Call
    checked: list[Call]
    verified: list[Candidate]
    searches_left: int
    tools_left: int
    evidence: list[dict]
    results: list[str]
    needs_tools: bool
    action_id: str
    approved: bool
    review_outcome: Literal["accepted", "stale", "rejected", "partial"]
    response: Literal["completed", "rejected"]


# The step names are also durable checkpoint and reporting identifiers.
STEPS = {
    "plan_turn": ("planner", {"plan"}, {"team", "action_id", "specialist"}),
    "research": ("research", {"research_result", "searches_left"}, set()),
    "api": ("api", {"api_calls"}, set()),
    "lookup": ("tool", {"lookup_call"}, set()),
    "retrieval": ("research", {"needs_tools", "searches_left", "evidence"}, set()),
    "tools": ("tool", {"results", "tools_left"}, set()),
    "execute": ("tool", {"results"}, set()),
    "review": ("reviewer", {"review_outcome"}, {"checked", "verified", "tools_left"}),
    **{role: (role, {"evidence", "searches_left"}, set()) for role in SPECIALISTS},
    "respond": ("response", {"response"}, set()),
}


class AgentInput(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    step: str
    attempt: int = Field(ge=1)
    state: State

    @property
    def role(self):
        return STEPS[self.step][0]

    @model_validator(mode="after")
    def validate_input(self):
        if (
            self.step not in STEPS
            or not {"owner_id", "session_id", "sequence"} <= self.state.keys()
        ):
            raise ValueError("Missing workflow identity or unknown step")
        if self.step in SPECIALISTS and (
            self.state.get("plan") != "specialist" or self.state.get("specialist") != self.step
        ):
            raise ValueError("Unassigned domain")
        if self.step in ("research", "api", "lookup") and self.step not in self.state.get(
            "team", {}
        ).get("tasks", []):
            raise ValueError("Unassigned specialist")
        return self


class AgentOutput(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    step: str
    updates: State

    @model_validator(mode="before")
    @classmethod
    def writable_fields(cls, data):
        step = data.get("step")
        changes = data.get("updates")
        if step not in STEPS or not isinstance(changes, dict):
            raise ValueError("Invalid step or patch")
        _, required, optional = STEPS[step]
        if not required <= changes.keys() <= required | optional:
            raise ValueError("Unexpected state patch")
        return data

    @model_validator(mode="after")
    def validate_plan(self):
        if self.step != "plan_turn":
            return self
        plan = self.updates["plan"]
        if ("team" in self.updates) != (plan == "team") or ("action_id" in self.updates) != (
            plan == "approval"
        ):
            raise ValueError("Invalid plan fields")
        if plan == "specialist":
            if self.updates.get("specialist") not in SPECIALISTS:
                raise ValueError("Unknown specialist")
        elif "specialist" in self.updates:
            raise ValueError("Unexpected specialist")
        if plan == "team":
            team = self.updates["team"]
            tasks = team["tasks"]
            if len(tasks) != len(set(tasks)) or ("api" in tasks and not team.get("probes")):
                raise ValueError("Invalid specialist assignment")
            probes = team.get("probes", [])
            if not set(probes) <= PROBES.keys() or len(probes) != len(set(probes)):
                raise ValueError("Invalid probe assignment")
            if "lookup" in tasks:
                lookup = team.get("lookup")
                if (
                    not lookup
                    or len(lookup) != 2
                    or not isinstance(lookup[0], str)
                    or lookup[0] not in ("get_item", "get_product")
                    or not isinstance(lookup[1], dict)
                ):
                    raise ValueError("Missing lookup arguments")
        return self
