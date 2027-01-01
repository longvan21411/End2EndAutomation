"""MCP discovery, direct execution and a live LangChain/BMF exercise."""

import argparse
import asyncio
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.messages import ToolMessage
from langchain_mcp_adapters.tools import load_mcp_tools
from langchain_openai import AzureChatOpenAI, ChatOpenAI
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


@asynccontextmanager
async def connect():
    params = StdioServerParameters(
        command=sys.executable, args=[str(Path(__file__).with_name("server.py"))]
    )
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            yield session


def bmf_model():
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    endpoint = os.environ["BMF_ENDPOINT"].rstrip("/")
    deployment = os.environ["BMF_DEPLOYMENT"]
    options = {
        "api_key": os.environ["BMF_API_KEY"],
        "temperature": 0,
        "timeout": 30,
        "max_retries": 0,
    }
    if endpoint.endswith("/chat/completions"):
        return ChatOpenAI(
            base_url=endpoint.removesuffix("/chat/completions"),
            model=deployment,
            use_responses_api=False,
            **options,
        )
    return AzureChatOpenAI(
        azure_endpoint=endpoint + "/api/openai",
        azure_deployment=deployment,
        api_version=os.environ["BMF_API_VERSION"],
        **options,
    )


async def ask(session, model, question):
    tools = await load_mcp_tools(session)
    agent = create_agent(
        model,
        tools,
        system_prompt=(
            "Use get_product for prices and calculate for all arithmetic. "
            "Keep prices in cents. Report tool failures without guessing."
        ),
    )
    result = await agent.ainvoke({"messages": [("user", question)]}, config={"recursion_limit": 10})
    return result["messages"]


QUESTION = "Look up product 1, then multiply its unit price by 3. Give the total in cents."


async def check_tools(session):
    listing = await session.list_tools()
    print("Discovered", [tool.name for tool in listing.tools])
    assert {"calculate", "get_product"} <= {tool.name for tool in listing.tools}
    product = await session.call_tool("get_product", {"product_id": 1})
    assert not product.isError, product.content
    print(product.structuredContent)
    price = product.structuredContent["unitPriceCents"]
    total = await session.call_tool("calculate", {"operation": "multiply", "a": price, "b": 3})
    assert not total.isError and total.structuredContent["result"] == 3897, total.content
    print("Total in cents", total.structuredContent["result"])
    for name, args, reason in [
        ("calculate", {"operation": "divide", "a": 1, "b": 0}, "divide by zero"),
        ("get_product", {"product_id": 999}, "Unknown product"),
    ]:
        error = await session.call_tool(name, args)
        assert error.isError and reason in error.content[0].text, error.content


async def check_agent(session):
    messages = await ask(session, bmf_model(), QUESTION)
    results = [m for m in messages if isinstance(m, ToolMessage)]
    for message in results:
        print(message.name, message.text)
    print(messages[-1].text)
    assert [m.name for m in results] == ["get_product", "calculate"]
    assert all(m.status == "success" for m in results)
    assert "3897" in results[-1].text and "3897" in messages[-1].text.replace(",", "")


async def main(live):
    async with connect() as session:
        await check_tools(session)
        if live:
            await check_agent(session)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bmf", action="store_true", help="Also run the live BMF agent")
    asyncio.run(main(parser.parse_args().bmf))
