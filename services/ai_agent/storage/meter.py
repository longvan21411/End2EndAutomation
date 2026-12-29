"""Request and graph-node scoped measurements. Never collect prompts or model output."""

from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from time import monotonic

from ..schemas import Usage

_current = ContextVar("token_calls", default=None)
_document = ContextVar("token_document", default=(None, None))


@contextmanager
def indexing(document_id, revision):
    token = _document.set((document_id, revision))
    try:
        yield
    finally:
        _document.reset(token)


@contextmanager
def measure(provider, model):
    calls = _current.get()
    usage = {}
    start = monotonic()
    date = datetime.now(UTC)
    status = "error"
    try:
        yield usage
        status = "ok"
    finally:
        if calls is not None:
            calls.append(
                (
                    provider,
                    model,
                    *_document.get(),
                    usage.get("input_tokens"),
                    usage.get("output_tokens"),
                    usage.get("total_tokens"),
                    int((monotonic() - start) * 1000),
                    status,
                    "provider" if provider == "BMF" else "local",
                    date,
                )
            )


def invoke(client, messages, deployment):
    with measure("BMF", deployment) as usage:
        reply = client.invoke(messages)
        if reply.usage_metadata is not None:
            usage.update(Usage.model_validate(reply.usage_metadata).model_dump())
        return reply


@contextmanager
def collect(db, owner, request_id, step, workflow=None, role=None, attempt=None, git_job=None):
    calls = []
    event = {}
    token = _current.set(calls)
    try:
        yield event
    finally:
        _current.reset(token)
        if role and "id" in event and not any(c[0] == "BMF" for c in calls):
            calls.append(
                (
                    "BMF",
                    None,
                    None,
                    None,
                    0,
                    0,
                    0,
                    event["duration"],
                    event["status"],
                    "step",
                    datetime.now(UTC),
                )
            )
        if calls:
            with db.cursor() as cur:
                cur.executemany(
                    """INSERT INTO ai_agent_token_usage
                    (owner_id,request_id,workflow_id,event_id,agent_role,step,attempt,
                     provider,model,document_id,revision,input_tokens,output_tokens,total_tokens,
                     duration_ms,status,usage_source,created_at,git_job_id)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    [
                        (
                            owner,
                            request_id,
                            workflow,
                            event.get("id"),
                            role,
                            "index" if call[2] else step,
                            attempt,
                            *call,
                            git_job,
                        )
                        for call in calls
                    ],
                )
