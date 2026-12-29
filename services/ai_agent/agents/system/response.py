"""Assemble a single verified reply."""

from ...rag import decision, retrieve
from .api import PROBES
from .reviewer import review_calls, verify

CLARIFY = "Choose health (/healthz), liveness (/livez), readiness (/readyz), or all three probes."


def respond(state, db, owner, repo, allowed, agent=None):
    tasks = state["team"]["tasks"]
    result = decision.local(CLARIFY)
    lines, citations = [], []
    if "research" in tasks:
        research = state["research_result"]
        result["retrieval"] = {"source": research["source"], "searches": research["searches"]}
        for candidate in state["verified"]:
            # A retry may resume after a revision change or permission revocation.
            text = verify(db, owner, repo, candidate, agent)
            if text:
                number = len(citations) + 1
                citations.append({"reference": number, **candidate["citation"]})
                lines.append(f"Document excerpt [{number}] — {text}")
        if not citations:
            lines.append(retrieve.MISSING)
            result["retrieval"]["issues"] = [{"code": "missing_evidence"}]
    calls = review_calls(state["checked"], allowed)
    for call in calls:
        name = call["name"]
        label = "GET " + PROBES[name][0] if name in PROBES else name
        if call["status"] != "ok":
            lines.append(f"Could not verify {label} ({call['status']}).")
        elif name in PROBES:
            lines.append(f"{label} returned HTTP 200 and {PROBES[name][1]} (in-process Flask).")
        else:
            lines.append(f"{label} returned {call['result']}.")
    return {
        **result,
        "answer": "\n".join(lines) or CLARIFY,
        "citations": citations,
        "tools_used": calls,
    }


def finalize(state, db, owner, repo, allowed, draft, agent=None):
    outcome = state["review_outcome"]
    if state.get("team"):
        return respond(state, db, owner, repo, allowed, agent)
    elif state.get("action_id"):
        return decision.local("Session renamed." if state["approved"] else "Action rejected.")
    elif outcome == "stale" and draft.get("retrieval", {}).get("source") == "git":
        return {
            **decision.local("Git evidence changed or access expired. Repeat the search."),
            "retrieval": {"source": "git", "searches": []},
        }
    elif outcome == "stale" or (
        draft.get("citations")
        and retrieve.visible(db, owner, repo, draft["citations"], agent) != draft["citations"]
    ):
        return {**decision.local(retrieve.MISSING), "retrieval": draft["retrieval"]}
    return None


DEPENDENCIES = ["Reviewer", "PostgreSQL", "API probe catalog"]
VERSION = 1
SKILLS = {"compose"}
