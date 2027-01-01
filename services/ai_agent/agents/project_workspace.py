"""Caller-specific overview. Never cache or copy native records into the dashboard."""

from typing import Literal, get_args

import psycopg
from pydantic import Field

from ..git import connections
from ..git.providers import Unavailable
from ..rag import ingest, project_knowledge
from ..storage.chat import Conflict
from . import (
    project_git,
    project_lessons,
    project_requirements,
    requirement_cases,
    requirement_profile,
    requirement_traceability,
)
from . import project_policy as policy

Panel = Literal[
    "knowledge", "terms", "architecture", "interfaces", "requirements", "repository", "lessons"
]


class Overview(policy.Query):
    panel: Panel | None = None
    limit: str = Field(default="25", pattern=r"^(?:[1-9]|[1-9][0-9]|100)$")
    cursor: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


def repositories(ctx, subject):
    skills = set(ctx.agent.skills.get("git", []))
    rows = []
    for repo in connections.assigned(ctx.db, ctx.agent.id, subject):
        grants = skills.intersection(repo["grants"])
        if grants.intersection(project_git.SKILLS.values()):
            rows.append((grants, repo["refs"]))
    links = []

    def supports(*names):
        return any(set(names) <= grants for grants, _ in rows)

    if "code.read" in ctx.actions and supports(
        "git_symbol_search", "git_dependency_analysis", "git_file_read"
    ):
        links.append("Code")
    if "impact.read" in ctx.actions and any(
        len(refs) > 1 and {"git_diff_analysis", "git_impact_analysis"} <= grants
        for grants, refs in rows
    ):
        links.append("Impact")
    if (
        "builds.read" in ctx.actions
        and "sources.search" in ctx.actions
        and ctx.agent.can("cicd", "pipeline_review")
        and supports("git_file_read", "git_repository_tree")
    ):
        links.append("Builds")
        if "incidents.read" in ctx.actions:
            links.append("Incidents")
    return len(rows), links, False


def summary(ctx, panel, subject, authorize):
    version = ctx.agent.configuration_version
    if panel == "repository":
        ctx.require("repository.read")
        if not ctx.agent.skills.get("git"):
            raise policy.Denied
        return repositories(ctx, subject)
    if panel == "requirements":
        q = project_requirements.Options(configuration_version=version)
        result = project_requirements.read(ctx, subject, q, authorize)
        links = []
        if "tests.read" in ctx.actions and all(
            ctx.agent.can("requirement", s)
            for s in (*requirement_cases.ACCESS, *requirement_traceability.SKILLS)
        ):
            links.append("Tests")
            if "plan.preview" in ctx.actions:
                links.append("Plans")
            if {"trace.read", "repository.read", "builds.read"} <= set(
                ctx.actions
            ) and ctx.agent.can("cicd", "pipeline_review"):
                links.append("Trace")
        return len(result["items"]), links, result["more"]
    if panel == "lessons":
        q = project_lessons.Read(configuration_version=version)
        count = len(project_lessons.read(ctx, "lessons", q)["items"])
        return count, [], count == 25
    ctx.require("sources.search")
    if panel != "knowledge":
        ctx.require(panel + ".read")
    docs = ctx.visible().values()
    if panel == "knowledge":
        present = {d["category"] for d in docs}
        return (
            len(docs),
            [k for k in get_args(project_knowledge.Category) if k not in present],
            False,
        )
    category = {"architecture": "architecture", "terms": "glossary", "interfaces": "api"}[panel]
    return sum(d["category"] == category for d in docs), [], False


def read(ctx, q, subject, authorize, denials):
    ctx.require("dashboard.read")
    items = []
    for panel in [q.panel] if q.panel else get_args(Panel):
        try:
            with ctx.db.transaction():
                data = summary(ctx, panel, subject, authorize)
                if summary(ctx, panel, subject, authorize) != data:
                    raise Conflict
            count, details, more = data
            card = {
                "count": count,
                "details": details,
                "more": more,
                "state": "ready" if count else "empty",
            }
        except (policy.Denied, requirement_profile.Denied, *denials):
            continue
        except (
            Conflict,
            requirement_profile.Refresh,
            Unavailable,
            ingest.Unavailable,
            psycopg.OperationalError,
        ):
            card = {"state": "unavailable"}
        items.append({"panel": panel, "link": "#project-" + panel, **card})
    caps = {
        "admin": ctx.admin,
        "reviewer": ctx.approver,
        "contributor": {"lessons.propose", "incidents.read", "sources.search"} <= set(ctx.actions),
    }
    scope = policy.digest(
        [
            str(ctx.owner),
            ctx.agent.id,
            ctx.revision,
            q.configuration_version,
            q.panel,
            q.limit,
            items,
            caps,
        ]
    )
    cursors = {policy.digest([scope, i]): i for i in range(1, len(items))}
    if q.cursor and q.cursor not in cursors:
        raise Conflict
    start = cursors.get(q.cursor, 0)
    end = start + int(q.limit)
    return {
        "items": items[start:end],
        "capabilities": caps,
        "revision": ctx.revision,
        "next_cursor": policy.digest([scope, end]) if end < len(items) else None,
        "gaps": ["Some summaries are unavailable."]
        if any(i["state"] == "unavailable" for i in items[start:end])
        else [],
    }
