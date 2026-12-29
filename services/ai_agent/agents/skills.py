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
from ..runner import browser, suites
from . import change_review, domains, web_graph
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
    review_handler: Callable | None = None
    analysis_handler: Callable | None = None
    job_handler: Callable | None = None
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
        if self.analysis_handler:
            entry.update(
                dispatch="analysis",
                available=True,
                schema_version=1,
                source=self.analysis_handler.__module__.replace(".", "/") + ".py",
                description=(module.ANALYSIS | module.CHANGES | module.PREVIEWS)[self.name],
                dependencies=["PostgreSQL", "git_repository_tree", "git_file_read", "Tree-sitter"],
                timeout_seconds=12,
                max_attempts=1,
                max_searches=0,
            )
            if self.name in module.CHANGES:
                entry["dependencies"].append("git_diff_analysis")
        if self.job_handler:
            entry.update(
                dispatch="job",
                effect="execute",
                available=True,
                schema_version=1,
                description="Run an approved chat scenario in an isolated Playwright browser.",
                source="services/ai_agent/runner/browser.py",
                dependencies=[
                    "PostgreSQL",
                    "git_repository_tree",
                    "git_file_read",
                    "api_contract_review",
                    "Approved browser worker",
                ],
                timeout_seconds=40,
                max_attempts=1,
                max_searches=0,
            )
            if self.name in module.JOBS:
                entry.update(
                    description=module.JOBS[self.name],
                    source="services/ai_agent/runner/suites.py",
                    dependencies=[
                        "PostgreSQL",
                        "git_repository_tree",
                        "git_file_read",
                        "test_generation",
                        "Approved isolated test profile",
                    ],
                    timeout_seconds=30,
                )
                if self.name == "patch_verification":
                    entry["timeout_seconds"] = 60
                    entry["dependencies"].extend(["test_execution", "patch_generation"])
        if self.name == "patch_generation":
            entry["dependencies"].extend(
                ["test_generation", "test_execution", "Failed regression run"]
            )
        if self.review_handler:
            entry.update(
                dispatch="review",
                available=True,
                schema_version=1,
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
            analysis_handler=suites.preview
            if name in getattr(module, "PREVIEWS", {})
            else change_review.review
            if name in getattr(module, "CHANGES", {})
            else web_graph.analyze
            if name in getattr(module, "ANALYSIS", {})
            else None,
            job_handler=suites.submit
            if name in getattr(module, "JOBS", {})
            else browser.submit
            if name == getattr(module, "JOB", None)
            else None,
            read_handler=READ_HANDLERS.get(name) if role == "git" else None,
            review_handler=domains.answer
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


def unavailable_skills(role):
    """Discovery only. Neither grant validation nor dispatch reads these declarations."""
    entries = {}
    for dispatch, dependencies, names in getattr(SYSTEM[role], "UNAVAILABLE", ()):
        if dispatch not in ("analysis", "job") or not dependencies:
            raise ValueError("Invalid skill declaration")
        for name in names:
            if (role, name) in SKILLS or name in entries:
                raise ValueError("Duplicate skill declaration")
            entries[name] = {
                "role": role,
                "name": name,
                "schema_version": 1,
                "dispatch": dispatch,
                "effect": "execute" if dispatch == "job" else "read",
                "dependencies": list(dependencies),
                "available": False,
                "max_attempts": 0,
                "max_searches": 0,
                "timeout_seconds": 0,
            }
    return list(entries.values())
