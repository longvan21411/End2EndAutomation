# MCP catalog and arithmetic

Follow [chat setup](CHAT.md) and [workflow setup](WORKFLOWS.md). Install the updated root requirements. No additional migration is needed after Phase 07. The application uses the MCP SDK with the existing LangChain registry and LangGraph tools node.

## Enable access

In the ignored root .env, grant tools by individual subject. This example replaces the full [tool permission map](TOOLS.md). Include every local tool and user you intend to retain. A blank map enables only the original local tools.

```dotenv
AI_AGENT_TOOL_PERMISSIONS='{"alice":["get_product","calculate","health"]}'
AI_CATALOG_ORIGIN=http://127.0.0.1:5177
```

For local development, start the sample catalog with .NET 10 and restart Flask workers. The app launches the Python server itself.

```sh
dotnet run --project bmf-ai-agents/mcp_demo/CatalogApi -- --urls http://127.0.0.1:5177
```

For Docker, run `docker compose --profile ai --profile mcp up -d --build --wait`. The optional mcp profile builds a separate ASP.NET container with no published host port. Compose sets the API's catalog origin to http://catalog:8080. The Python worker needs child process support, pipes and access to the bundled server script. The catalog can start independently. Check a product lookup after startup to confirm HTTP readiness.

## Verify discovery and chat

Use the individual bearer token for both GET requests. No query parameters are accepted.

- `/api/ai-agent/mcp/servers` returns an items array with name catalog and boolean available. This probes stdio discovery only. HTTP lookup can still fail.
- `/api/ai-agent/mcp/tools` returns items with name, description and parameters from local schemas. Unauthorized tools are omitted. Both lists are empty for users without grants.

Send this body to POST /api/ai-agent/chat with your own session ID.

```json
{
  "session_id": "00000000-0000-0000-0000-000000000001",
  "message": "Look up product 1 and multiply its unit price by 3. Give the total in cents.",
  "use_documents": false
}
```

Expect get_product to return unitPriceCents 1299 and calculate to return 3897. Verify tools_used on the response and session history. Completed calls save a generated ID, allowlisted name, status and validated result. Arguments, raw errors and remote descriptions are excluded. Tool results are shared with BMF. Grounded answers and /infer remain tool-free.

## Failure handling and scope

Each authorized discovery request or ordinary chat turn opens one stdio session. The worker allows two concurrent sessions, ten seconds for initialization and listing, six seconds per tool and five seconds for catalog HTTP operations. The existing six-call and three-round chat limits apply. Busy or unavailable servers leave local tools and ordinary chat usable. Unknown IDs yield not_found, division by zero yields invalid_arguments and catalog connection failures yield failed. The next turn starts a fresh process.

Only the packaged server and fixed read-only contracts are supported. Keep the operator-controlled catalog origin on a trusted internal network. Future remote MCP connections require explicit approval of the server, tools and data sent, an HTTPS origin allowlist, certificate verification, scoped credentials, egress restrictions, timeouts and per-user grants. Keep commands, URLs and credentials out of prompts.

Run `RUN_MCP_CATALOG=1 scripts/check-ai-chat.sh` with Docker, .NET 10 and the Python environment installed. It uses disposable PostgreSQL, an ephemeral loopback catalog, real stdio calls and simulated model replies. Run `.venv/bin/python -m unittest tests.test_ai_mcp.MCPTests` for offline checks.
