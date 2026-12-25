"""One stdio session per authorized request, shared across model rounds."""

import os
import sys
from contextlib import ExitStack, contextmanager
from pathlib import Path
from threading import BoundedSemaphore

import anyio
from anyio.from_thread import start_blocking_portal
from pydantic import Field

from observability import ai

from ..tools.local import Arguments, Calculation

SERVER = Path(__file__).resolve().parents[3] / "bmf-ai-agents/mcp_demo/server.py"
DISCOVERY_SECONDS = 10
CALL_SECONDS = 6
_slots = BoundedSemaphore(2)


class Lookup(Arguments):
    product_id: int = Field(gt=0, le=2**31 - 1)


class Product(Arguments):
    id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=120, pattern=r"^[^\x00-\x1f]+$")
    unitPriceCents: int = Field(gt=0)


class Total(Arguments):
    result: float


# Only local contracts and descriptions may reach the model.
CONTRACTS = {
    "get_product": ("Read a catalog product with unit price in US cents.", Lookup, Product),
    "calculate": ("Calculate arithmetic, keeping product prices in cents.", Calculation, Total),
}


async def discover(session):
    with anyio.fail_after(DISCOVERY_SECONDS):
        await session.initialize()
        listing = await session.list_tools()
    available = set()
    for tool in listing.tools:
        if tool.name not in CONTRACTS:
            continue
        expected = CONTRACTS[tool.name][1].model_json_schema()["properties"]
        actual = tool.inputSchema.get("properties", {})
        if (
            actual.keys() == expected.keys()
            and set(tool.inputSchema.get("required", [])) == expected.keys()
            and all(
                actual[k].get("type") == v["type"] and actual[k].get("enum") == v.get("enum")
                for k, v in expected.items()
            )
        ):
            available.add(tool.name)
    return available


async def request(session, name, args):
    with anyio.fail_after(CALL_SECONDS):
        return await session.call_tool(name, args)


class Catalog:
    def __init__(self, stack, origin, allowed):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        params = StdioServerParameters(
            command=sys.executable, args=[str(SERVER)], env={"AI_CATALOG_ORIGIN": origin}
        )
        log = stack.enter_context(open(os.devnull, "w"))
        self.portal = stack.enter_context(start_blocking_portal())

        # Keep each SDK cancel scope in its owning task through teardown.
        def enter(cm):
            return stack.enter_context(self.portal.wrap_async_context_manager(cm))

        reader, writer = enter(stdio_client(params, errlog=log))
        self.session = enter(ClientSession(reader, writer))
        self.names = self.portal.call(discover, self.session) & allowed

    def call(self, name, **args):
        if name not in self.names:
            raise PermissionError
        reply = self.portal.call(request, self.session, name, args)
        if reply.isError:
            detail = getattr(reply.content[0], "text", "") if reply.content else ""
            if name == "get_product" and "Unknown product ID" in detail:
                raise LookupError
            if name == "calculate" and "Cannot divide by zero" in detail:
                raise ValueError
            raise RuntimeError("MCP tool failed")
        result = CONTRACTS[name][2].model_validate(reply.structuredContent)
        if name == "get_product" and result.id != args["product_id"]:
            raise RuntimeError("Mismatched product")
        return result.model_dump()


@contextmanager
def connect(allowed, origin):
    if not CONTRACTS.keys() & allowed or not _slots.acquire(blocking=False):
        yield None
        return
    stack = ExitStack()
    try:
        try:
            catalog = Catalog(stack, origin, allowed)
            ai.DEPENDENCIES.labels("mcp", "ok").inc()
        except Exception:
            ai.DEPENDENCIES.labels("mcp", "error").inc()
            catalog = None
        yield catalog
    finally:
        try:
            stack.close()
        except Exception:
            # A disconnected child must not invalidate an otherwise successful chat.
            pass
        finally:
            _slots.release()
