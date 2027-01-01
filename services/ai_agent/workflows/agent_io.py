"""Allowlisted node snapshots. Never serialize raw state, messages or tool payloads."""

from ..agents.domains import SPECIALISTS


def capture(project, *args):
    # An older checkpoint or unexpected value must not interrupt a chat turn.
    try:
        return project(*args)
    except (AttributeError, KeyError, TypeError, ValueError):
        return {"unavailable": True}


def call_summary(call):
    return {"name": call["name"], "status": call["status"]}


def calls(items):
    return [call_summary(call) for call in items]


def inputs(step, state, payload, history):
    assignment = state.get("team", {})
    if step in SPECIALISTS or step in ("plan_turn", "research", "retrieval", "tools"):
        data = {"message_sequence": state["sequence"], "history_messages": len(history)}
        if step != "tools":
            data.update(
                source=payload.source, use_documents=payload.use_documents, top_k=payload.top_k
            )
        if step == "plan_turn":
            data["requested_action"] = "rename_session" if payload.action else None
        return data
    if step == "api":
        return {"probes": assignment["probes"]}
    if step == "lookup":
        name, args = assignment["lookup"]
        return {"tool": name, "id": args.get("item_id", args.get("product_id"))}
    if step == "execute":
        return {"operation": "rename_session", "approved": state["approved"]}
    data = {"plan": state["plan"]}
    if "approved" in state:
        data["approved"] = state["approved"]
    if step == "review":
        checks = list(state.get("api_calls", []))
        if "lookup_call" in state:
            checks.append(state["lookup_call"])
        data.update(
            calls=calls(checks),
            candidates=len(state.get("research_result", {}).get("candidates", [])),
            citations=len(state.get("evidence", [])),
            result_count=len(state.get("results", [])),
        )
    elif step == "respond":
        data.update(
            review=state["review_outcome"],
            checked=calls(state.get("checked", [])),
            verified=len(state.get("verified", [])),
        )
    return data


def outputs(step, result, draft):
    if step == "plan_turn":
        tasks = (
            [result["specialist"]]
            if "specialist" in result
            else result.get("team", {}).get("tasks", [])
        )
        return {"plan": result["plan"], "tasks": tasks}
    if step in SPECIALISTS:
        return {
            "skill": draft["tools_used"][0]["name"]
            if draft.get("tools_used")
            else SPECIALISTS[step].SKILL,
            "source": draft["retrieval"]["source"],
            "citations": sum(s["matches"] for s in draft["retrieval"]["searches"])
            if draft["retrieval"]["source"] == "git"
            else len(result["evidence"]),
            "answer_characters": len(draft["answer"]),
        }
    if step in ("research", "retrieval"):
        search = result["research_result"] if step == "research" else draft["retrieval"]
        data = {
            "source": search["source"],
            "matches_per_search": [len(s["references"]) for s in search["searches"]],
        }
        if step == "research":
            data["candidates"] = len(search["candidates"])
        else:
            data.update(citations=len(result["evidence"]), needs_tools=result["needs_tools"])
        return data
    if step == "api":
        return {
            "probes": [
                {
                    **call_summary(call),
                    "http_status": (call["result"] or {}).get("code"),
                    "status_value": (call["result"] or {}).get("status"),
                }
                for call in result["api_calls"]
            ]
        }
    if step == "lookup":
        return call_summary(result["lookup_call"])
    if step == "tools":
        return {"calls": calls(draft["tools_used"]), "answer_characters": len(draft["answer"])}
    if step == "execute":
        return {"operation": "rename_session", "executed": True}
    if step == "review":
        return {
            "verdict": result["review_outcome"],
            "checked": calls(result.get("checked", [])),
            "verified": len(result.get("verified", [])),
        }
    return {
        "response": result["response"],
        "answer_characters": len(draft["answer"]),
        "citations": len(draft.get("citations", [])),
        "calls": calls(draft.get("tools_used", [])),
    }
