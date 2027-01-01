"""AI metrics. Labels come from application contracts, never client or model text."""

from functools import wraps

from prometheus_client import Counter, Histogram

TOKENS = Counter("ai_tokens", "Reported BMF token usage", ["direction"])
DEPENDENCIES = Counter(
    "ai_dependency_checks", "Observed dependency operation outcomes", ["component", "outcome"]
)
RETRIEVAL = Counter("ai_retrieval", "Actual retrieval attempts", ["kind", "outcome"])
TOOLS = Counter("ai_tool_calls", "Tool attempts including denials", ["tool", "outcome"])
WORKFLOWS = Counter("ai_workflows", "Workflow transitions", ["state"])
APPROVALS = Counter("ai_approvals", "Committed approval decisions", ["decision"])
STEPS = Histogram(
    "ai_step_duration_seconds",
    "Workflow stage latency",
    ["role", "outcome"],
    buckets=(0.01, 0.1, 0.5, 1, 3, 10, 30, 60, 180),
)


def observed(component):
    """Count actual operations, including failed attempts, independently of response replay."""

    def decorate(fn):
        @wraps(fn)
        def call(*args, **kwargs):
            try:
                result = fn(*args, **kwargs)
            except Exception:
                DEPENDENCIES.labels(component, "error").inc()
                raise
            DEPENDENCIES.labels(component, "ok").inc()
            return result

        return call

    return decorate


def retrieval(kind):
    def decorate(fn):
        @wraps(fn)
        def call(*args, **kwargs):
            try:
                result = fn(*args, **kwargs)
            except Exception:
                RETRIEVAL.labels(kind, "error").inc()
                raise
            RETRIEVAL.labels(kind, "hit" if result else "empty").inc()
            return result

        return call

    return decorate
