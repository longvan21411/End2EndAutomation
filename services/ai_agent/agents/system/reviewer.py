"""Validate citations and operation results."""

from uuid import UUID

from ...rag import retrieve
from ...storage.documents import ACCESS
from .research import digest


def verify(db, owner, repo, candidate, agent=None):
    excerpt = canonical_excerpt(db, owner, repo, candidate["citation"], agent)
    if excerpt and digest(excerpt) == candidate.get("digest"):
        return excerpt
    return None


def canonical_excerpt(db, owner, repo, ref, agent):
    try:
        document = UUID(ref["document_id"])
        ordinal = int(ref["chunk_id"])
        revision = ref["revision"]
        if not 0 <= ordinal < 2**31 or type(revision) is not int or not 0 < revision < 2**31:
            return None
    except (KeyError, TypeError, AttributeError, ValueError):
        return None
    if agent and agent.id != "general" and document not in agent.retrieval_documents:
        return None
    if (
        agent
        and document in agent._collection_pins
        and agent._collection_pins[document] != revision
    ):
        return None
    row = db.execute(
        f"""SELECT source,locator,excerpt,scope FROM ai_chunks
        JOIN ai_documents USING(document_id,revision)
        WHERE {ACCESS} AND status='ready' AND document_id=%s AND revision=%s AND ordinal=%s""",
        (owner, repo, document, revision, ordinal),
    ).fetchone()
    if not row:
        return None
    if agent and row["scope"] not in agent.sources:
        return None
    canonical = {
        "document_id": str(document),
        "revision": ref["revision"],
        "chunk_id": str(ordinal),
        "source": row["source"],
        **row["locator"],
    }
    return row["excerpt"] if canonical == ref else None


def verify_git(db, owner, agent, draft, config):
    from ...git import browse

    if not draft or draft.get("retrieval", {}).get("source") != "git":
        return True
    for call in draft.get("tools_used", []):
        if (
            call["name"] not in browse.SEARCH
            and call["name"] not in browse.COMPARE
            and call["name"] not in browse.REQUESTS
            and call["name"] not in browse.IMPACT
        ):
            continue
        try:
            q = browse.Read.model_validate(call["result"]["query"])
            if (
                not q.revision
                or (q.skill in browse.SEARCH and not q.matches)
                or (q.skill in browse.COMPARE and not q.base_revision)
                or q.skill != call["name"]
                or call["result"]["agent"] != agent.id
            ):
                return False
            subject = db.execute(
                "SELECT subject FROM ai_principals WHERE owner_id=%s", (owner,)
            ).fetchone()["subject"]
            browse.execute(db, agent, subject, q, config)
        except (
            browse.Unavailable,
            browse.Clarify,
            browse.Unsupported,
            KeyError,
            TypeError,
            ValueError,
        ):
            return False
    return True


def review_calls(calls, allowed):
    from .api import PROBES

    checked = []
    for call in calls:
        name = call["name"]
        if name not in allowed:
            call = {**call, "status": "denied", "result": None}
        elif name in PROBES and call["status"] == "ok":
            if call["result"] != {"code": 200, "status": PROBES[name][1]}:
                call = {**call, "status": "unverified", "result": None}
        checked.append(call)
    return checked


def check(state, db, owner, repo, allowed, agent=None):
    if state.get("approved") is False:
        return {"review_outcome": "rejected"}
    if state.get("team"):
        calls = list(state.get("api_calls", []))
        if "lookup_call" in state:
            calls.append(state["lookup_call"])
        checked = review_calls(calls, allowed)
        candidates = state.get("research_result", {}).get("candidates", [])
        verified = [c for c in candidates if verify(db, owner, repo, c, agent)]
        tasks = state["team"]["tasks"]
        partial = (
            not tasks
            or any(c["status"] != "ok" for c in checked)
            or "research" in tasks
            and (not verified or len(verified) != len(candidates))
        )
        return {
            "review_outcome": "partial" if partial else "accepted",
            "checked": checked,
            "verified": verified,
            "tools_left": 6 - len(calls),
        }
    refs = state.get("evidence", [])
    if refs and retrieve.visible(db, owner, repo, refs, agent) != refs:
        return {"review_outcome": "stale"}
    if agent and agent._collection_pins:
        for ref in refs:
            if UUID(ref["document_id"]) in agent._collection_pins:
                citation = {k: v for k, v in ref.items() if k != "reference"}
                if not canonical_excerpt(db, owner, repo, citation, agent):
                    return {"review_outcome": "stale"}
    return {"review_outcome": "accepted"}


DEPENDENCIES = ["PostgreSQL", "Research", "API probe catalog"]
VERSION = 1
SKILLS = {"verify"}
