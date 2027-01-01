"""A durable graph per chat turn. Checkpoints carry references, never clients or credentials."""

from functools import partial
from time import monotonic
from uuid import uuid4

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from psycopg.types.json import Jsonb
from pydantic import ValidationError

from observability import ai

from ..agents import domains, execution
from ..agents.contracts import STEPS, AgentInput, AgentOutput, State
from ..agents.skills import SKILLS
from ..agents.system import api, planner, research, response, reviewer, tool
from ..git import browse, lessons, telemetry
from ..rag import ingest
from ..storage import chat, meter
from ..storage.database import connect
from . import agent_io, review, store


class ContractFailure(Exception):
    pass


class InferenceFailure(Exception):
    def __init__(self, response):
        super().__init__("Inference unavailable")
        self.response = response


def build(db, row, payload, history, lookup, invoke, allowed, repo, agent, app, revalidate=None):
    wid = row["workflow_id"]
    owner = row["owner_id"]
    builder = StateGraph(State)
    api_allowed = allowed.intersection(agent.skills.get("api", []))
    tool_allowed = allowed.intersection(agent.skills.get("tool", []))
    allowed = api_allowed | tool_allowed

    def node(name):
        role = STEPS[name][0]

        def register(fn):
            def run(state):
                with meter.collect(
                    db, owner, row.get("request_id"), name, wid, role, row["attempts"] + 1
                ) as event:
                    with telemetry.capture(row["attempts"] + 1) as calls:
                        return execute_node(state, event, calls)

            def execute_node(state, event, calls):
                snapshot = {
                    "input": agent_io.capture(agent_io.inputs, name, state, payload, history)
                }
                if role == "git":
                    calls.update(skill="git_review", result="ok")
                if role == "react_express":
                    calls.update(skill="web_review", result="ok")
                start = monotonic()
                try:
                    if role not in agent.skills:
                        raise chat.Conflict
                    try:
                        task = AgentInput(step=name, attempt=row["attempts"] + 1, state=state)
                        if (
                            task.state["owner_id"],
                            task.state["session_id"],
                            task.state["sequence"],
                        ) != (str(owner), str(row["session_id"]), row["sequence"]):
                            raise ContractFailure
                        result = AgentOutput(step=name, updates=fn(task)).updates
                    except ValidationError:
                        raise ContractFailure from None
                except Exception as exc:
                    snapshot["output"] = {"error": type(exc).__name__}
                    if role in ("git", "react_express") or calls["provider_calls"]:
                        calls["result"] = (
                            "timeout"
                            if isinstance(exc, TimeoutError)
                            or (isinstance(exc, InferenceFailure) and exc.response[1] == 504)
                            else "error"
                        )
                        snapshot["output"].update(calls)
                    ai.STEPS.labels(role, "error").observe(monotonic() - start)
                    event.update(
                        store.event(db, wid, name, "error", start, role, agent_io=snapshot)
                    )
                    raise
                usage = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
                if (name in ("retrieval", "tools") or name in domains.SPECIALISTS) and row[
                    "draft"
                ].get("model"):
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
                snapshot["output"] = agent_io.capture(agent_io.outputs, name, result, row["draft"])
                if role in ("git", "react_express") or calls["provider_calls"]:
                    if calls.get("timed_out"):
                        calls["result"] = "timeout"
                    elif calls["provider_errors"] and calls.get("result") == "denied":
                        calls["result"] = "unavailable"
                    if calls.get("result") in ("stale", "partial", "ambiguous"):
                        outcome = "partial"
                    elif calls.get("result", "ok") != "ok":
                        outcome = "error"
                    snapshot["output"].update(calls)
                ai.STEPS.labels(role, outcome).observe(monotonic() - start)
                event.update(store.event(db, wid, name, outcome, start, role, usage, snapshot))
                return result

            builder.add_node(name, run)
            return run

        return register

    @node("plan_turn")
    def plan(task: AgentInput):
        item = review.action(db, wid)
        if item:
            return {"plan": "approval", "action_id": str(item["action_id"])}
        return planner.route(payload, history, agent)

    @node("research")
    def documents(task: AgentInput):
        result = research.research(payload, history, lookup)
        return {"research_result": result, "searches_left": 3 - len(result["searches"])}

    @node("api")
    def probes(task: AgentInput):
        state = task.state
        return {"api_calls": api.api(app, state["team"]["probes"], api_allowed)}

    @node("lookup")
    def lookup_one(task: AgentInput):
        state = task.state
        lookup_task = state["team"]["lookup"]
        try:
            call = tool.lookup_tool(lookup_task, tool_allowed, app.config["AI_CATALOG_ORIGIN"])
        except (TimeoutError, ConnectionError) as exc:
            call = {
                "name": lookup_task[0],
                "call_id": str(uuid4()),
                "result": None,
                "status": "timeout" if isinstance(exc, TimeoutError) else "unavailable",
            }
        return {"lookup_call": call}

    def stage(result):
        if isinstance(result, tuple):
            raise InferenceFailure(result)
        db.execute("UPDATE ai_workflows SET draft=%s WHERE workflow_id=%s", (Jsonb(result), wid))
        row["draft"] = result

    def domain(task: AgentInput):
        if task.role == "git" and payload.message.startswith("/git "):
            stage(browse.draft(db, agent, owner, payload.message, app.config))
        if not row["draft"]:
            try:
                result = execution.dispatch(
                    task,
                    domains.SPECIALISTS[task.role].SKILL,
                    agent,
                    payload,
                    history,
                    partial(lookup, official_question=payload.message)
                    if task.role == "react_express"
                    else partial(lookup, design_question=payload.message)
                    if task.role == "ui_ux"
                    else lookup,
                    invoke,
                    workflow_id=wid,
                    request_id=row["request_id"],
                )
            except PermissionError:
                raise ContractFailure from None
            if result.provider_error:
                raise InferenceFailure(result.provider_error)
            if result.status == "timed_out":
                raise TimeoutError
            if result.status != "success":
                raise ContractFailure
            draft = result.data.model_dump(exclude_unset=True)
            if task.role == "requirement" and row.get("requirement_profile"):
                draft["retrieval"]["requirement_profile"] = row["requirement_profile"]
            stage(draft)
        result = row["draft"]
        return {
            "evidence": result.get("citations", []),
            "searches_left": 3 - len(result["retrieval"]["searches"]),
        }

    for role in domains.SPECIALISTS:
        node(role)(domain)
        builder.add_edge(role, "review")

    @node("retrieval")
    def retrieval(task: AgentInput):
        if not row["draft"]:
            stage(research.draft(payload, history, lookup, invoke, tool_allowed))
        result = row["draft"]
        return {
            "needs_tools": "answer" not in result,
            "searches_left": 3 - len(result["retrieval"]["searches"]),
            "evidence": result.get("citations", []),
        }

    @node("tools")
    def tools(task: AgentInput):
        if not row["draft"] or "answer" not in row["draft"]:
            if not agent.can("tool", "chat"):
                raise chat.Conflict
            stage(tool.draft(payload, history, invoke, tool_allowed, row["draft"]))
        calls = row["draft"]["tools_used"]
        return {"results": [call["call_id"] for call in calls], "tools_left": 6 - len(calls)}

    def approval(state):
        value = interrupt({"action_id": state["action_id"]})
        return {"approved": value is True}

    builder.add_node("approval", approval)

    @node("execute")
    def execute(task: AgentInput):
        state = task.state
        skill = SKILLS["tool", "rename_session"]
        if (
            not agent.can(skill.role, skill.name)
            or not skill.requires_approval
            or state.get("approved") is not True
        ):
            raise chat.Conflict
        review.execute(db, row, state["action_id"])
        return {"results": [state["action_id"]]}

    @node("review")
    def check(task: AgentInput):
        state = task.state
        if revalidate:
            revalidate()
        if lessons.QUERY.search(payload.message) and not lessons.supported(
            db, owner, repo, agent, state.get("evidence", [])
        ):
            return {"review_outcome": "stale"}
        if not reviewer.verify_git(db, owner, agent, row["draft"], app.config):
            return {"review_outcome": "stale"}
        return reviewer.check(state, db, owner, repo, allowed, agent)

    @node("respond")
    def respond(task: AgentInput):
        state = task.state
        if revalidate:
            revalidate()
        result = response.finalize(state, db, owner, repo, allowed, row["draft"], agent)
        if result is not None:
            stage(result)
        return {"response": "rejected" if state["review_outcome"] == "rejected" else "completed"}

    builder.add_edge(START, "plan_turn")

    def route(state):
        if state["plan"] == "team":
            return state["team"]["tasks"] or ["review"]
        if state["plan"] == "specialist":
            return state["specialist"]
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
    return builder


def run(db, row, payload, history, lookup, invoke, allowed, repo, agent, app, revalidate=None):
    builder = build(
        db, row, payload, history, lookup, invoke, allowed, repo, agent, app, revalidate
    )
    # LangGraph checkpoints in a background pipeline. Sharing its connection with
    # node queries can race pipeline teardown while psycopg is fetching a row.
    with connect(app.config["AI_DATABASE"]) as checkpoints:
        graph = builder.compile(checkpointer=PostgresSaver(checkpoints))
        return _execute(graph, db, row, agent.max_attempts)


def _execute(graph, db, row, max_attempts):
    wid = row["workflow_id"]
    owner = row["owner_id"]
    config = {"configurable": {"thread_id": str(wid)}, "recursion_limit": 12}
    snap = graph.get_state(config)
    item = review.action(db, wid)
    start = monotonic()
    # Hard crashes can consume a try without reaching the exception handler.
    # A committed action still requires finalization, never a second mutation.
    if (
        row["attempts"] >= max_attempts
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
    except (InferenceFailure, ingest.Unavailable, ContractFailure, TimeoutError) as exc:
        terminal = (
            attempts["attempts"] >= max_attempts
            or isinstance(exc, ContractFailure)
            or isinstance(exc, InferenceFailure)
            and not exc.response[0]["error"]["retryable"]
        )
        with db.transaction():
            store.event(db, wid, "run", "error", start)
            if terminal:
                db.execute(
                    "UPDATE ai_workflows SET status='failed',draft=NULL WHERE workflow_id=%s",
                    (wid,),
                )
        ai.WORKFLOWS.labels("failed" if terminal else "interrupted").inc()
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


def run_project_reads(roles, worker):
    """Opt-in read graph. SQL owns leases and checkpoints, never graph state."""
    if tuple(roles) not in (
        ("requirements",),
        ("requirements", "git"),
        ("requirements", "tests"),
        ("requirements", "git", "tests"),
    ):
        raise ValueError("Invalid read plan")
    builder = StateGraph(dict)

    def node(role, state):
        worker(role)
        return None

    for role in roles:
        builder.add_node(role, partial(node, role))
        builder.add_edge(START if role == "requirements" else "requirements", role)
        if role != "requirements" or len(roles) == 1:
            builder.add_edge(role, END)
    builder.compile().invoke({}, {"max_concurrency": 2})
