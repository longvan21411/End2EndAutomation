# AI Phase 08 — MCP integration

Start with notebook 07 and bmf-ai-agents/mcp_demo/.

## Implementation

Connect the Python MCP server and ASP.NET Core catalog through a managed stdio client. Discover and allowlist typed tools, enforce permissions and timeouts, record calls and close connections. Register tools with LangChain and LangGraph. Expose sanitized GET /api/ai-agent/mcp/servers and /tools under the same MCP prefix. Document container runtime and approved future remote connections.

## Verification

Discover tools and calculate an order total from a returned price. Test unknown products, division by zero, session recovery, unavailable servers and unrelated chat continuity.
