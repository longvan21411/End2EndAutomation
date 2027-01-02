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
from ..rag import requirements
from ..runner import browser, journey, proposals_ui, suites
from . import change_review, domains, ui_system, web_graph
from .contracts import ReviewArguments, ReviewDraft
from .system import api, planner, research, response, reviewer, tool, website_crawl

MANAGEMENT_ONLY = frozenset({"website_crawl"})

SYSTEM = MappingProxyType(
    {
        "planner": planner,
        "research": research,
        "website_crawl": website_crawl,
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
        if self.name in proposals_ui.SKILLS:
            entry.update(
                dispatch="analysis",
                available=True,
                schema_version=1,
                description=proposals_ui.SKILLS[self.name],
                source="services/ai_agent/runner/proposals_ui.py",
                dependencies=["ui_review", "Authorized finding", "PostgreSQL"],
            )
        if self.name == "ui_visual_regression":
            entry.update(
                dispatch="analysis",
                available=True,
                schema_version=1,
                description="Compare images and manage baselines with approver rights.",
                source="services/ai_agent/runner/visual.py",
                dependencies=["ui_screenshot_analysis", "Authorized media download", "PostgreSQL"],
            )
        if self.name in journey.SKILLS:
            entry.update(
                dispatch="job",
                available=True,
                schema_version=1,
                effect="execute",
                description=journey.SKILLS[self.name],
                source="services/ai_agent/runner/journey.py",
                dependencies=["ui_review", "Approved inspection grant", "Chromium"]
                + ([] if self.name == journey.SKILL else [journey.SKILL]),
            )
        if self.name == "ui_responsive_analysis":
            entry.update(
                dispatch="job",
                available=True,
                schema_version=1,
                effect="execute",
                description="Measure responsive layouts across emulated viewport and stress cases.",
                source="services/ai_agent/runner/responsive.py",
                dependencies=["ui_review", "Approved inspection grant", "Chromium"],
            )
        if self.name == "ui_accessibility_audit":
            entry.update(
                dispatch="job",
                available=True,
                schema_version=1,
                effect="execute",
                description="Audit selected WCAG criteria and record separate manual observations.",
                source="services/ai_agent/runner/accessibility.py",
                dependencies=[
                    "ui_review",
                    "Approved inspection grant",
                    "axe-core 4.10.3",
                    "PostgreSQL",
                ],
            )
        if self.name == "ui_screenshot_analysis":
            entry.update(
                dispatch="job",
                available=True,
                schema_version=1,
                effect="execute",
                description="Analyze a reviewed, masked guest image in an authorized inspection.",
                source="services/ai_agent/runner/media.py",
                dependencies=[
                    "ui_review",
                    "Approved inspection and media grants",
                    "Encrypted storage",
                ],
            )
        if self.name in ui_system.SKILLS:
            entry.update(
                dispatch="analysis",
                available=True,
                schema_version=1,
                description=ui_system.SKILLS[self.name],
                source="services/ai_agent/agents/ui_system.py",
                dependencies=["ui_review", "git_repository_tree", "git_file_read", "PostgreSQL"],
            )
        if self.name == "requirement_extract":
            entry.update(
                dispatch="analysis",
                available=True,
                schema_version=1,
                effect="write",
                description="Extract local, source-linked requirement drafts for human review.",
                source="services/ai_agent/agents/requirement_extraction.py",
                dependencies=[
                    "requirement_review",
                    "knowledge",
                    "Approved project source",
                    "PostgreSQL",
                ],
            )
        if self.name in {"requirement_classify", "requirement_normalize"}:
            entry.update(
                dispatch="analysis",
                available=True,
                schema_version=1,
                effect="write",
                description=(
                    "Classify requirement scope levels and behavior/quality attributes."
                    if self.name == "requirement_classify"
                    else "Normalize measurable constraints and boundary operators."
                ),
                source="services/ai_agent/agents/requirement_classification.py",
                dependencies=[
                    "requirement_review",
                    "knowledge",
                    "requirement_extract",
                    "PostgreSQL",
                ],
            )
        if self.name in {
            "ambiguity_detection",
            "completeness_analysis",
            "duplicate_detection",
            "testability_analysis",
        }:
            entry.update(
                dispatch="analysis",
                available=True,
                schema_version=1,
                effect="write",
                description=f"Run local {self.name.replace('_', ' ')} on requirement drafts.",
                source="services/ai_agent/agents/requirement_quality.py",
                dependencies=[
                    "requirement_review",
                    "knowledge",
                    "requirement_extract",
                    "PostgreSQL",
                ],
            )
        if self.role == "requirement" and self.name in module.WORKSPACE:
            entry.update(
                dispatch="analysis",
                available=True,
                schema_version=1,
                effect="read" if self.name == "requirement_report" else "write",
                description=f"Run {self.name.replace('_', ' ')} on selected requirement revisions.",
                source=f"services/ai_agent/agents/{module.WORKSPACE[self.name]}.py",
                dependencies=[
                    "requirement_review",
                    "knowledge",
                    "requirement_extract",
                    "PostgreSQL",
                ],
            )
        if self.name in requirements.SKILLS:
            entry.update(
                dispatch="retrieval",
                available=True,
                schema_version=1,
                description=requirements.SKILLS[self.name],
                source="services/ai_agent/rag/requirements.py",
                dependencies=["knowledge", "Assigned guidance", "PostgreSQL", "MiniLM", "ChromaDB"],
            )
        if self.name == "ui_knowledge_search":
            entry.update(
                dispatch="retrieval",
                available=True,
                schema_version=1,
                description="Search assigned, reviewed design sections by project and authority.",
                source="services/ai_agent/rag/design.py",
                dependencies=["knowledge", "Assigned guidance", "PostgreSQL", "MiniLM", "ChromaDB"],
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
