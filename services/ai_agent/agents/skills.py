"""Role-qualified capabilities. Configuration can select only registered skills."""

from collections.abc import Callable
from dataclasses import dataclass
from types import MappingProxyType

from ..git import indexing, synchronization
from ..git.browse import BROWSE, browse
from ..git.comparison import COMPARE, compare
from ..git.history import HISTORY, history
from ..git.impact import IMPACT, analyze
from ..git.pull_requests import REQUESTS, pull_request
from ..git.search import SEARCH, search
from ..git.write_catalog import WRITES
from . import domains
from .contracts import ReviewArguments, ReviewDraft
from .system import api, planner, research, response, reviewer, tool

SYSTEM = MappingProxyType(
    {
        "planner": planner,
        "research": research,
        "api": api,
        "tool": tool,
        "reviewer": reviewer,
        "response": response,
        **domains.SPECIALISTS,
    }
)


@dataclass(frozen=True)
class Skill:
    role: str
    name: str
    requires_approval: bool = False
    handler: Callable | None = None
    read_handler: Callable | None = None
    timeout_seconds: float = 120
    max_attempts: int = 3
    max_searches: int = 3

    def grant(self):
        # This exact representation contributes to historical configuration hashes.
        return {"role": self.role, "name": self.name, "requires_approval": self.requires_approval}

    def describe(self):
        module = SYSTEM[self.role]

        entry = {
            **self.grant(),
            "version": module.VERSION,
            "description": BROWSE.get(self.name, module.__doc__),
            "source": module.__name__.replace(".", "/") + ".py",
            "dependencies": module.DEPENDENCIES,
            "effect": "write" if self.requires_approval else "read",
        }
        if self.name in (indexing.SKILL, synchronization.SKILL):
            entry.update(
                description="Index authorized committed source and configuration for a project.",
                effect="index",
                source="services/ai_agent/git/indexing.py",
                dependencies=[
                    "PostgreSQL",
                    "Approved Git provider",
                    "Tree-sitter",
                    "MiniLM",
                    "ChromaDB",
                ],
            )
        if self.name == synchronization.SKILL:
            entry.update(
                description="Refresh permitted source snapshots manually or on a schedule.",
                source="services/ai_agent/git/synchronization.py",
            )
        if self.name in WRITES:
            entry.update(
                description=WRITES[self.name],
                source="services/ai_agent/git/actions.py",
                dependencies=["PostgreSQL", "Managed local Git"],
                max_attempts=1,
            )
        if self.read_handler:
            entry.update(
                source=self.read_handler.__module__.replace(".", "/") + ".py",
                dependencies=["PostgreSQL", "Approved Git provider"],
            )
        if self.name in COMPARE or self.name in REQUESTS:
            entry["dependencies"].extend(["Git CLI", "Tree-sitter"])
        if self.name in IMPACT:
            entry["dependencies"].extend(["Ready source index", "Tree-sitter", "Git CLI"])
        if self.name in SEARCH:
            entry["dependencies"].extend(
                ["Ready source index", "MiniLM and ChromaDB for similarity"]
            )
        if self.handler:
            entry.update(
                arguments=ReviewArguments.__name__,
                result=ReviewDraft.__name__,
                timeout_seconds=self.timeout_seconds,
                max_attempts=self.max_attempts,
                max_searches=self.max_searches,
            )
        return entry


READ_HANDLERS = {
    **dict.fromkeys(BROWSE, browse),
    **dict.fromkeys(HISTORY, history),
    **dict.fromkeys(IMPACT, analyze),
    **dict.fromkeys(SEARCH, search),
    **dict.fromkeys(COMPARE, compare),
    **dict.fromkeys(REQUESTS, pull_request),
}


SKILLS = MappingProxyType(
    {
        (role, name): Skill(
            role,
            name,
            requires_approval=(role, name) == ("tool", "rename_session") or name in WRITES,
            read_handler=READ_HANDLERS.get(name) if role == "git" else None,
            handler=domains.answer
            if role in domains.SPECIALISTS and name == module.SKILL
            else None,
        )
        for role, module in SYSTEM.items()
        for name in sorted(module.SKILLS)
    }
)


def manifest(assignments):
    return [
        SKILLS[role, name].grant()
        for role in sorted(assignments)
        for name in sorted(assignments[role])
    ]


def skill_schemas():
    return {model.__name__: model.model_json_schema() for model in (ReviewArguments, ReviewDraft)}


def catalog_skills():
    return [SKILLS[key].describe() for key in sorted(SKILLS)]
