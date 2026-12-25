"""Run with stdio. Reserve stdout for MCP protocol messages."""

import operator
import os
from typing import Literal

import httpx
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, FiniteFloat, PositiveInt

server = FastMCP("catalog")
ORIGIN = os.environ.get("AI_CATALOG_ORIGIN", "http://127.0.0.1:5177").rstrip("/")


class Product(BaseModel):
    id: PositiveInt
    name: str
    unitPriceCents: PositiveInt


@server.tool()
def calculate(
    operation: Literal["add", "subtract", "multiply", "divide"], a: FiniteFloat, b: FiniteFloat
) -> float:
    """Apply the requested arithmetic operation to a and b, in that order."""
    operations = {
        "add": operator.add,
        "subtract": operator.sub,
        "multiply": operator.mul,
        "divide": operator.truediv,
    }
    if operation == "divide" and b == 0:
        raise ValueError("Cannot divide by zero")
    return operations[operation](a, b)


@server.tool()
async def get_product(product_id: PositiveInt) -> Product:
    """Look up a product by ID. Unit prices are in US cents."""
    async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
        try:
            response = await client.get(f"{ORIGIN}/products/{product_id}")
            if response.status_code == 404:
                raise ValueError("Unknown product ID")
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise ValueError("Catalog unavailable. Check the ASP.NET Core API.") from error
        return Product.model_validate(response.json())


if __name__ == "__main__":
    server.run(transport="stdio")
