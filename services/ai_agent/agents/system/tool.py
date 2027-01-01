"""Run authorized chat tools and approved actions."""

from ...mcp import client
from ...tools import registry


def lookup_tool(task, allowed, origin):
    name, args = task
    with client.connect(allowed & {name}, origin) as catalog:
        return registry.execute(name, args, allowed, catalog)


def draft(payload, history, invoke, allowed, previous):
    result = invoke(payload.message, history, allowed=allowed)
    if isinstance(result, dict):
        result["retrieval"] = (previous or {}).get("retrieval", {"source": "chat", "searches": []})
    return result


DEPENDENCIES = ["Tool registry", "MCP catalog for external tools", "BMF for chat"]
VERSION = 1
SKILLS = {"chat", "rename_session", *registry.TOOLS, *registry.MCP_TOOLS}
