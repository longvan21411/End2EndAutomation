"""Retrieve authorized evidence and produce grounded drafts."""

import re
from hashlib import sha256

from ...rag import decision, ingest


def digest(text):
    return sha256(text.encode()).hexdigest()


def research(payload, history, lookup):
    source, question = decision.plan(payload, history)
    deployment = re.search(r"\bdeploy(?:ment|ing)?\b", payload.message, re.I)
    if deployment:
        question = "Deployment documentation, deployment steps and rollout"
    unavailable = False

    def search(query):
        nonlocal unavailable
        if not unavailable:
            try:
                return lookup(source, query)
            except (ingest.Unavailable, TimeoutError):
                unavailable = True
        return []

    hits, attempts = decision.collect(question, search)
    candidates = [
        {"citation": h["citation"], "digest": digest(h["excerpt"])}
        for h in hits
        if not deployment or "deploy" in h["excerpt"].lower()
    ]
    return {
        "source": source,
        "searches": attempts,
        "candidates": candidates[: min(3, payload.top_k)],
    }


def draft(payload, history, lookup, invoke, allowed):
    return decision.answer(payload, history, lookup, invoke, allowed, defer_tools=True)


DEPENDENCIES = ["PostgreSQL", "ChromaDB", "MiniLM", "BMF for grounded answers"]
VERSION = 1
SKILLS = {"knowledge", "repository", "chat_memory", "lessons_learned"}
