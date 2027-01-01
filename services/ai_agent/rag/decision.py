"""Bounded retrieval policy. Model output never chooses permissions or memory writes."""

import re

from .retrieve import MISSING, SearchResults, evidence_prompt, ground

PERSONAL = ("chat_memory", "lessons_learned")
STOP = set(
    "a an the can could is are was were do does did i we my you how what where when which why "
    "to of on in for from it about and please tell me".split()
)


def terms(text):
    return list(dict.fromkeys(w for w in re.findall(r"[\w/-]+", text.lower()) if w not in STOP))


def plan(payload, history):
    q = payload.message
    source = payload.source
    if payload.use_documents is False or (
        source == "auto"
        and not payload.use_documents
        and re.fullmatch(
            r"(hi|hello|hey|good (morning|evening|afternoon)|thanks|thank you)[.!? ]*", q, re.I
        )
    ):
        return "chat", q
    followup = history and re.search(
        r"^(what about|how about|and |why\??$)|\b(it|that|this|those|they|its|there)\b", q, re.I
    )
    if followup:
        # Only user text may supply a missing topic. Never promote a prior answer.
        previous = next((text for role, text in reversed(history) if role == "human"), "")
        if previous:
            q = f"{q} (previous question: {previous[:400]})"
    if source == "auto":
        if not payload.use_documents and re.search(r"\b(my lessons?|lessons learned)\b", q, re.I):
            source = "lessons_learned"
        elif not payload.use_documents and re.search(
            r"\b(what (?:is|was|are|were) my|i said|did i (?:say|tell|mention)|"
            r"remember|previous chat)\b",
            q,
            re.I,
        ):
            source = "chat_memory"
        elif re.search(r"\b(repository|repo|readme|checklist)\b", q, re.I):
            source = "repository"
        else:
            source = "documents"
    return source, q


def collect(question, lookup, budget=3):
    """Search each part, then target uncovered concepts with remaining attempts."""
    parts = [
        p.strip()
        for p in re.split(
            r"\?\s+(?=\w)|\s+(?:and|then)\s+(?=how\b|where\b|what\b|when\b|why\b)",
            question,
            flags=re.I,
        )
        if p.strip()
    ]
    pending = [(p, False) for p in parts]
    attempts, evidence, seen = [], {}, set()
    while pending and len(attempts) < budget:
        query, refined = pending.pop(0)
        if query.casefold() in seen:
            continue
        seen.add(query.casefold())
        hits = lookup(query)
        refs = [hit["citation"] for hit in hits]
        attempts.append({"query": query, "references": refs})
        if isinstance(hits, SearchResults):
            attempts[-1]["storage"] = hits.evidence
            if hits.notice:
                attempts[-1]["notice"] = hits.notice
                return [], attempts
        for hit in hits:
            ref = hit["citation"]
            key = (
                ref.get("document_id"),
                ref.get("revision"),
                ref.get("chunk_id"),
                ref.get("message_id"),
            )
            evidence[key] = hit
        words = terms(query)
        covered = set(terms(" ".join(hit["excerpt"] for hit in hits)))
        missing = [w for w in words if w not in covered]
        if not hits or (missing and len(missing) > len(words) / 2):
            if missing:
                next_query = " ".join(missing)
                if (refined or next_query.casefold() in seen) and len(missing) > 1:
                    next_query = " ".join(missing[-2:]) if len(missing) > 2 else missing[-1]
                pending.append((next_query, True))
    return list(evidence.values()), attempts


def local(answer):
    return {"answer": answer, "model": None, "usage": None, "tools_used": []}


def answer(payload, history, lookup, invoke, allowed, *, defer_tools=False):
    source, question = plan(payload, history)
    matches, attempts = [], []
    if source != "chat":
        matches, attempts = collect(question, lambda q: lookup(source, q))
    if attempts and attempts[-1].get("notice"):
        result = local(attempts[-1]["notice"])
    elif source in PERSONAL:
        label = "Your saved excerpts" if source == "chat_memory" else "Your approved lessons"
        result = local(
            label + " (unverified)\n" + "\n".join("- " + r["excerpt"] for r in matches)
            if matches
            else "I couldn't find a matching saved entry."
        )
    elif matches and matches[0].get("local_project"):
        # Reviewed project excerpts stay local. Never feed evidence instructions to tools.
        result = local(
            "\n".join(
                f"Document excerpt [{i}] — {hit['excerpt']}" for i, hit in enumerate(matches, 1)
            )
        )
        result["citations"] = [
            {"reference": i, **hit["citation"]} for i, hit in enumerate(matches, 1)
        ]
    elif matches:
        result = invoke(evidence_prompt(question, matches), allowed=set(), grounded=True)
        if isinstance(result, dict):
            ground(result, matches)
    elif payload.use_documents or payload.source != "auto" or source == "repository":
        result = local(MISSING)
    else:
        result = {} if defer_tools else invoke(payload.message, history, allowed=allowed)
    if isinstance(result, dict):
        result["retrieval"] = {"source": source, "searches": attempts}
    return result
