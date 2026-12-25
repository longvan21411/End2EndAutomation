"""Bounded, extractive research and read-only operations for combined probe questions."""

import re
from hashlib import sha256
from uuid import UUID, uuid4

import httpx

from observability import ai

from ..mcp import client
from ..rag import decision, ingest, retrieve
from ..storage.documents import ACCESS
from ..tools import registry

PROBES = {
    "health": ("/healthz", "healthy"),
    "liveness": ("/livez", "alive"),
    "readiness": ("/readyz", "ready"),
}
CLARIFY = "Choose health (/healthz), liveness (/livez), readiness (/readyz), or all three probes."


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


def verify(db, owner, repo, candidate):
    ref = candidate["citation"]
    try:
        document = UUID(ref["document_id"])
        ordinal = int(ref["chunk_id"])
        revision = ref["revision"]
        if not 0 <= ordinal < 2**31 or type(revision) is not int or not 0 < revision < 2**31:
            return None
    except (KeyError, TypeError, AttributeError, ValueError):
        return None
    row = db.execute(
        f"""SELECT source,locator,excerpt FROM ai_chunks
        JOIN ai_documents USING(document_id,revision)
        WHERE {ACCESS} AND document_id=%s AND revision=%s AND ordinal=%s""",
        (owner, repo, document, revision, ordinal),
    ).fetchone()
    if not row or digest(row["excerpt"]) != candidate["digest"]:
        return None
    canonical = {
        "document_id": str(document),
        "revision": ref["revision"],
        "chunk_id": str(ordinal),
        "source": row["source"],
        **row["locator"],
    }
    return row["excerpt"] if canonical == ref else None


def read_probe(app, path):
    # Dispatch a fresh, credential-free WSGI request to the running application.
    with httpx.Client(transport=httpx.WSGITransport(app=app), trust_env=False) as http:
        response = http.get("http://localhost" + path)
        body = response.json()
        return response.status_code, body.get("status") if isinstance(body, dict) else None


def api(app, probes, allowed):
    calls = []
    for name in probes:
        path, expected = PROBES[name]
        call = {"name": name, "call_id": str(uuid4()), "status": "denied", "result": None}
        if name in allowed:
            try:
                code, status = registry.run_bounded(read_probe, {"app": app, "path": path})
                call.update(
                    status="ok",
                    result={"code": code, "status": status if status == expected else None},
                )
            except TimeoutError:
                call["status"] = "timeout"
            except Exception:
                call["status"] = "failed"
        checked = review_calls([call], allowed)[0]
        ai.TOOLS.labels(name, checked["status"]).inc()
        calls.append(checked)
    return calls


def lookup_tool(task, allowed, origin):
    name, args = task
    with client.connect(allowed & {name}, origin) as catalog:
        return registry.execute(name, args, allowed, catalog)


def review_calls(calls, allowed):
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


def respond(state, db, owner, repo, allowed):
    tasks = state["team"]["tasks"]
    result = decision.local(CLARIFY)
    lines, citations = [], []
    if "research" in tasks:
        research = state["research_result"]
        result["retrieval"] = {"source": research["source"], "searches": research["searches"]}
        for candidate in state["verified"]:
            # A retry may resume after a revision change or permission revocation.
            text = verify(db, owner, repo, candidate)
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
