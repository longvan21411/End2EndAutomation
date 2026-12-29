"""Dispatch a server-assigned read within the current metered LangGraph node."""

from time import monotonic

from ..schemas import ChatRequest
from .contracts import AgentInput, ReviewArguments, SkillInvocation, SkillResult
from .skills import SKILLS


def dispatch(
    task: AgentInput,
    name: str,
    agent,
    payload: ChatRequest,
    history,
    lookup,
    invoke,
    *,
    workflow_id,
    request_id,
) -> SkillResult:
    start = monotonic()
    skill = SKILLS.get((task.role, name))
    if (
        not skill
        or not skill.review_handler
        or skill.requires_approval
        or not agent.can(task.role, name)
        or not agent.permits(payload)
        or payload.action
        or str(payload.session_id) != task.state["session_id"]
        or task.attempt > min(agent.max_attempts, skill.max_attempts)
    ):
        raise PermissionError("Skill unavailable")

    context = SkillInvocation(
        owner_id=task.state["owner_id"],
        session_id=task.state["session_id"],
        workflow_id=str(workflow_id),
        request_id=request_id,
        assistant_id=agent.id,
        configuration_version=agent.configuration_version,
        role=task.role,
        skill=name,
        attempt=task.attempt,
        timeout_seconds=min(skill.timeout_seconds, agent.model_timeout_seconds),
        searches_left=min(skill.max_searches, task.state["searches_left"]),
    )
    args = ReviewArguments.model_validate(
        payload.model_dump(include=set(ReviewArguments.model_fields))
    )
    searches = 0
    invoked = False

    def remaining():
        seconds = context.timeout_seconds - (monotonic() - start)
        if seconds <= 0:
            raise TimeoutError
        return seconds

    def search(source, query):
        nonlocal searches
        remaining()
        if searches >= context.searches_left:
            raise TimeoutError
        searches += 1
        return lookup(source, query)

    def infer(*args, **kwargs):
        nonlocal invoked
        if invoked or kwargs.get("allowed") != set():
            raise PermissionError("Review accepts one tool-free inference")
        invoked = True
        return invoke(*args, **kwargs, timeout_cap=remaining())

    def outcome(status, **fields):
        return SkillResult(
            invocation=context,
            elapsed_ms=int((monotonic() - start) * 1000),
            status=status,
            **fields,
        )

    try:
        raw = skill.review_handler(context.role, agent, args, history, search, infer)
        if isinstance(raw, tuple):
            error = raw[0]["error"]
            return outcome(
                "timed_out" if raw[1] == 504 else "failed",
                error_code=error["code"],
                retryable=error["retryable"],
                provider_error=raw,
            )
        remaining()
    except TimeoutError:
        return outcome("timed_out", error_code="agent_timeout", retryable=True)
    return outcome("success", data=raw)
