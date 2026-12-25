import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from threading import BoundedSemaphore
from uuid import uuid4

from observability import ai, health_snapshot, liveness_snapshot, readiness_snapshot

from ..mcp.client import CONTRACTS
from . import local


@dataclass(frozen=True)
class Tool:
    description: str
    schema: type[local.Arguments]
    run: Callable | None


TOOLS = {
    "calculator": Tool(
        "Calculate a binary arithmetic operation.", local.Calculation, local.calculator
    ),
    "current_datetime": Tool(
        "Get local time using an IANA timezone, e.g. Asia/Bangkok.",
        local.Clock,
        local.current_datetime,
    ),
    "get_item": Tool("Look up a public item by ID.", local.Lookup, local.get_item),
    "list_items": Tool("List the first public items.", local.Listing, local.list_items),
    "health": Tool("Check platform health and service status.", local.Arguments, health_snapshot),
    "liveness": Tool("Check platform liveness.", local.Arguments, liveness_snapshot),
    "readiness": Tool("Check platform readiness.", local.Arguments, readiness_snapshot),
    "selected_metrics": Tool(
        "Read worker HTTP totals and active requests.", local.Arguments, local.selected_metrics
    ),
}


MCP_TOOLS = {
    name: Tool(description, schema, None) for name, (description, schema, _) in CONTRACTS.items()
}


def definitions(allowed, catalog=None):
    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": tool.description,
                "parameters": tool.schema.model_json_schema(),
            },
        }
        for name, tool in (TOOLS | MCP_TOOLS).items()
        if name in TOOLS or (catalog and name in catalog.names)
        if name in allowed
    ]


TIMEOUT_SECONDS = 1
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="ai-read")
_slots = BoundedSemaphore(4)


def run_bounded(handler, kwargs):
    # Never queue more work behind timed-out reads. A slot stays busy until the read exits.
    if not _slots.acquire(blocking=False):
        raise TimeoutError
    try:
        future = _pool.submit(handler, **kwargs)
    except Exception:
        _slots.release()
        raise
    future.add_done_callback(lambda _: _slots.release())
    return future.result(timeout=TIMEOUT_SECONDS)


def execute(name, args, allowed, catalog=None):
    result = _execute(name, args, allowed, catalog)
    ai.TOOLS.labels(result["name"], result["status"]).inc()
    return result


def _execute(name, args, allowed, catalog):
    tool = TOOLS.get(name) or MCP_TOOLS.get(name)
    summary = {
        "call_id": str(uuid4()),
        "name": name if tool else "unknown",
        "status": "denied",
        "result": None,
    }
    if not tool or name not in allowed:
        return summary
    try:
        parsed = tool.schema.model_validate(args)
        if tool.run:
            summary["result"] = run_bounded(tool.run, parsed.model_dump())
        elif catalog and name in catalog.names:
            summary["result"] = catalog.call(name, **parsed.model_dump())
        else:
            summary["status"] = "unavailable"
            return summary
        summary["status"] = "ok"
    except TimeoutError:
        summary["status"] = "timeout"
    except ValueError:
        summary["status"] = "invalid_arguments"
    except LookupError:
        summary["status"] = "not_found"
    except Exception:
        summary["status"] = "failed"
    return summary


def permissions(raw, subject):
    if not subject:
        return frozenset()
    if not raw:
        return frozenset(TOOLS)
    try:
        mapping = json.loads(raw)
        names = mapping.get(subject, []) if isinstance(mapping, dict) else []
        if isinstance(names, list) and all(isinstance(n, str) for n in names):
            return frozenset(TOOLS | MCP_TOOLS).intersection(names)
    except (ValueError, TypeError):
        pass
    return frozenset()
