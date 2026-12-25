"""A durable graph per chat turn. Checkpoints carry references, never clients or credentials."""

from time import monotonic
from typing import Literal, TypedDict

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from psycopg.types.json import Jsonb

from observability import ai

from ..agents import team
from ..rag import decision, ingest, retrieve
from ..storage import chat
from . import review, store

MAX_ATTEMPTS = 3


class State(TypedDict, total=False):
    owner_id: str
    session_id: str
    sequence: int
    plan: Literal["approval", "tools", "retrieval", "team"]
    team: dict
    research_result: dict
    api_calls: list[dict]
    lookup_call: dict
    checked: list[dict]
    verified: list[dict]
    searches_left: int
    tools_left: int
    evidence: list[dict]
    results: list[str]
    needs_tools: bool
    action_id: str
    approved: bool
    review_outcome: Literal["accepted", "stale", "rejected", "partial"]
    response: Literal["completed", "rejected"]


class InferenceFailure(Exception):
    def __init__(self, response):
        super().__init__("Inference unavailable")
        self.response = response


def build(db, row, payload, history, lookup, invoke, allowed, repo, app):
    wid = row["workflow_id"]
    owner = row["owner_id"]
    builder = StateGraph(State)

    def node(name, role):
        def register(fn):
            def run(state):
                start = monotonic()
                try:
                    result = fn(state)
                except Exception:
                    ai.STEPS.labels(role, "error").observe(monotonic() - start)
                    store.event(db, wid, name, "error", start, role)
                    raise
                usage = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
                if name in ("retrieval", "tools") and row["draft"].get("model"):
                    usage = row["draft"].get("usage")
                outcome = "ok"
                if (
                    name == "research"
                    and not result["research_result"]["candidates"]
                    or name == "api"
                    and any(c["status"] != "ok" for c in result["api_calls"])
                    or name == "lookup"
                    and result["lookup_call"]["status"] != "ok"
                    or result.get("review_outcome") in ("partial", "stale")
                ):
                    outcome = "partial"
                ai.STEPS.labels(role, outcome).observe(monotonic() - start)
                store.event(db, wid, name, outcome, start, role, usage)
                return result

            builder.add_node(name, run)
            return run

        return register

    @node("plan_turn", "planner")
    def plan(state):
        item = review.action(db, wid)
        if item:
            return {"plan": "approval", "action_id": str(item["action_id"])}
        assignment = team.plan(payload)
        if assignment is not None:
            return {"plan": "team", "team": assignment}
        source, _ = decision.plan(payload, history)
        return {"plan": "tools" if source == "chat" else "retrieval"}

    @node("research", "research")
    def documents(state):
        result = team.research(payload, history, lookup)
        return {"research_result": result, "searches_left": 3 - len(result["searches"])}

    @node("api", "api")
    def probes(state):
        return {"api_calls": team.api(app, state["team"]["probes"], allowed)}

    @node("lookup", "tool")
    def lookup_one(state):
        return {
            "lookup_call": team.lookup_tool(
                state["team"]["lookup"], allowed, app.config["AI_CATALOG_ORIGIN"]
            )
        }

    def stage(result):
        if isinstance(result, tuple):
            raise InferenceFailure(result)
        db.execute("UPDATE ai_workflows SET draft=%s WHERE workflow_id=%s", (Jsonb(result), wid))
        row["draft"] = result

    @node("retrieval", "research")
    def research(state):
        if not row["draft"]:
            stage(decision.answer(payload, history, lookup, invoke, allowed, defer_tools=True))
        result = row["draft"]
        return {
            "needs_tools": "answer" not in result,
            "searches_left": 3 - len(result["retrieval"]["searches"]),
            "evidence": result.get("citations", []),
        }

    @node("tools", "tool")
    def tools(state):
        if not row["draft"] or "answer" not in row["draft"]:
            result = invoke(payload.message, history, allowed=allowed)
            if isinstance(result, dict):
                result["retrieval"] = (row["draft"] or {}).get(
                    "retrieval", {"source": "chat", "searches": []}
                )
            stage(result)
        calls = row["draft"]["tools_used"]
        return {"results": [call["call_id"] for call in calls], "tools_left": 6 - len(calls)}

    def approval(state):
        value = interrupt({"action_id": state["action_id"]})
        return {"approved": value is True}

    builder.add_node("approval", approval)

    @node("execute", "tool")
    def execute(state):
        review.execute(db, row, state["action_id"])
        return {"results": [state["action_id"]]}

    @node("review", "reviewer")
    def check(state):
        if state.get("approved") is False:
            return {"review_outcome": "rejected"}
        if state.get("team"):
            calls = list(state.get("api_calls", []))
            if "lookup_call" in state:
                calls.append(state["lookup_call"])
            checked = team.review_calls(calls, allowed)
            candidates = state.get("research_result", {}).get("candidates", [])
            verified = [c for c in candidates if team.verify(db, owner, repo, c)]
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
        if refs and retrieve.visible(db, owner, repo, refs) != refs:
            return {"review_outcome": "stale"}
        return {"review_outcome": "accepted"}

    @node("respond", "response")
    def respond(state):
        outcome = state["review_outcome"]
        if state.get("team"):
            stage(team.respond(state, db, owner, repo, allowed))
        elif state.get("action_id"):
            stage(decision.local("Session renamed." if state["approved"] else "Action rejected."))
        elif outcome == "stale":
            stage({**decision.local(retrieve.MISSING), "retrieval": row["draft"]["retrieval"]})
        return {"response": "rejected" if outcome == "rejected" else "completed"}

    builder.add_edge(START, "plan_turn")

    def route(state):
        if state["plan"] == "team":
            return state["team"]["tasks"] or ["review"]
        return state["plan"]

    builder.add_conditional_edges("plan_turn", route)
    for specialist in ("research", "api", "lookup"):
        builder.add_edge(specialist, "review")
    builder.add_conditional_edges("retrieval", lambda s: "tools" if s["needs_tools"] else "review")
    builder.add_edge("tools", "review")
    builder.add_conditional_edges("approval", lambda s: "execute" if s["approved"] else "review")
    builder.add_edge("execute", "review")
    builder.add_edge("review", "respond")
    builder.add_edge("respond", END)
    return builder.compile(checkpointer=PostgresSaver(db))


def run(db, row, payload, history, lookup, invoke, allowed, repo, app):
    wid = row["workflow_id"]
    owner = row["owner_id"]
    config = {"configurable": {"thread_id": str(wid)}, "recursion_limit": 12}
    graph = build(db, row, payload, history, lookup, invoke, allowed, repo, app)
    snap = graph.get_state(config)
    item = review.action(db, wid)
    start = monotonic()
    # Hard crashes can consume a try without reaching the exception handler.
    # A committed action still requires finalization, never a second mutation.
    if (
        row["attempts"] >= MAX_ATTEMPTS
        and not (item and item["executed_at"])
        and (snap.next or not snap.values)
    ):
        db.execute(
            "UPDATE ai_workflows SET status='failed',draft=NULL WHERE workflow_id=%s", (wid,)
        )
        ai.WORKFLOWS.labels("failed").inc()
        raise chat.Conflict
    attempts = db.execute(
        """UPDATE ai_workflows SET attempts=attempts+1
        WHERE workflow_id=%s AND status='running' RETURNING attempts""",
        (wid,),
    ).fetchone()
    if not attempts:
        raise chat.Conflict
    try:
        if not snap.values or snap.next:
            data = None
            if snap.interrupts and item and item["decision"]:
                data = Command(resume=item["decision"] == "approve")
            elif not snap.values:
                data = State(
                    owner_id=str(owner),
                    session_id=str(row["session_id"]),
                    sequence=row["sequence"],
                    searches_left=3,
                    tools_left=6,
                )
            graph.invoke(data, config, durability="sync")
            snap = graph.get_state(config)
    except (InferenceFailure, ingest.Unavailable):
        with db.transaction():
            store.event(db, wid, "run", "error", start)
            if attempts["attempts"] >= MAX_ATTEMPTS:
                db.execute(
                    "UPDATE ai_workflows SET status='failed',draft=NULL WHERE workflow_id=%s",
                    (wid,),
                )
        ai.WORKFLOWS.labels(
            "failed" if attempts["attempts"] >= MAX_ATTEMPTS else "interrupted"
        ).inc()
        raise
    if snap.interrupts:
        with db.transaction():
            store.event(db, wid, "approval", "pending", start)
            db.execute(
                "UPDATE ai_workflows SET status='awaiting_approval' WHERE workflow_id=%s", (wid,)
            )
    else:
        status = snap.values["response"]
        with db.transaction():
            chat.finish(db, owner, row["session_id"], row["sequence"], row["draft"])
            db.execute(
                """UPDATE ai_workflows SET status=%s,draft=NULL,updated_at=now()
                WHERE workflow_id=%s""",
                (status, wid),
            )
    ai.WORKFLOWS.labels("awaiting_approval" if snap.interrupts else status).inc()
    return store.get(db, owner, wid)
