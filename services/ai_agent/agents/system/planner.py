"""Route a turn to permitted specialists."""

import re

from ...rag import decision
from .. import domains
from .api import PROBES


def plan(payload):
    if decision.plan(payload, [])[0] in decision.PERSONAL:
        return None
    text = payload.message.lower()
    words = set(re.findall(r"[a-z]+|[0-9]+", text))
    probes = [n for n, (path, _) in PROBES.items() if n in words or path[1:] in words]
    if "probes" in words and words & {"three", "all", "3"}:
        probes = list(PROBES)
    live = bool(
        words & {"check", "test", "passing", "now", "current", "status", "live", "run", "verify"}
    )
    docs = bool(
        words
        & {
            "docs",
            "documentation",
            "explain",
            "describe",
            "meaning",
            "deployment",
            "deploy",
            "readme",
            "what",
        }
    )
    if not probes:
        if "probe" in words or (live and words & {"database", "postgres", "redis"}):
            return {"tasks": []}
        return None
    if (
        not live
        and not docs
        and not words & {"probe", "probes", "healthz", "livez", "readyz"}
        and len(words) > 3
    ):
        return None
    if "://" in text or words & {"database", "redis", "postgres"}:
        return {"tasks": []}
    tasks = []
    if payload.use_documents is not False and (
        docs or not live or payload.use_documents or payload.source != "auto"
    ):
        tasks.append("research")
    if live or not docs or ("deployment" in words and "probes" in words):
        tasks.append("api")
    match = re.search(r"\b(product|item)\s+(?:id\s*)?#?([1-9]\d{0,8})\b", text)
    lookup = None
    if match:
        kind, ident = match.groups()
        lookup = [f"get_{kind}", {f"{kind}_id": int(ident)}]
        tasks.append("lookup")
    return {"tasks": tasks, "probes": probes, "lookup": lookup}


def collection_request(payload, agent):
    return (
        agent.id != "general"
        and bool(agent.sources)
        and payload.use_documents is not False
        and payload.source not in decision.PERSONAL
        and not payload.message.startswith("/git ")
        and bool(
            re.search(r"^/research(?:\s|$)|\b(?:my|assigned) collections?\b", payload.message, re.I)
        )
    )


def route(payload, history, agent):
    if collection_request(payload, agent):
        return {"plan": "retrieval"}
    if payload.message.startswith("/git ") and "git" in agent.skills:
        return {"plan": "specialist", "specialist": "git"}
    assignment = plan(payload)
    if assignment is not None and agent.id != "general":
        tasks = assignment["tasks"]
        if (
            "api" in tasks
            and "api" not in agent.skills
            or "lookup" in tasks
            and not agent.can("tool", assignment["lookup"][0])
            or "research" in tasks
            and not agent.sources
            or not tasks
        ):
            assignment = None
    if assignment is not None:
        return {"plan": "team", "team": assignment}
    source, _ = decision.plan(payload, history)
    if source not in decision.PERSONAL:
        role = domains.select(payload.message, agent)
        if role:
            return {"plan": "specialist", "specialist": role}
    return {"plan": "tools" if source == "chat" else "retrieval"}


DEPENDENCIES = ["Retrieval policy", "API probe catalog"]
VERSION = 1
SKILLS = {"route"}
