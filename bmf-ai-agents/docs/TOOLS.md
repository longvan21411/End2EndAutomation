# Read-only chat tools

Use the [chat setup](CHAT.md) with a BMF deployment that supports OpenAI function calling. Update the root requirements for the IANA time zone database and restart workers. Phase 04 uses the existing PostgreSQL tools_used field. No migration is needed for an up-to-date Phase 03 database.

POST /api/ai-agent/chat lets the model select tools. POST /infer stays stateless and tool-free. There is no public tool execution endpoint.

| Tool | Input and result |
| --- | --- |
| calculator | Numeric a and b with operation add, subtract, multiply or divide. Returns a finite value. |
| current_datetime | IANA timezone such as Asia/Bangkok, default UTC. Returns local ISO time with offset. |
| get_item | Positive integer item_id. Returns public item fields or not_found. |
| list_items | Optional limit from 1 to 20, default 10. Returns the first items and count. |
| health | Service status and uptime without host diagnostics. |
| liveness | Current liveness probe status. |
| readiness | Current readiness probe status and ready flag. |
| selected_metrics | Worker HTTP request count and active request gauge without labels. |

The last four accept an empty object. Tools use shared local reads. Item data and metric values can differ across Gunicorn workers. Item text is limited to 200 characters per field and filtered for common credential and URL patterns. Keep sensitive content out of public items. Tool results go to BMF and are retained with completed assistant messages.

## Permissions and limits

[MCP tools](MCP.md) require explicit grants. The defaults and one-second local execution timeout apply only to the eight tools above.

By default every authenticated individual chat user can use all eight reads. The shared application token cannot access chat. Set AI_AGENT_TOOL_PERMISSIONS in the ignored root .env to restrict users by the same stable IDs as AI_AGENT_USER_TOKENS. Restart workers after changes.

```dotenv
AI_AGENT_TOOL_PERMISSIONS='{"alice":["calculator","current_datetime"],"bob":["health","liveness","readiness"]}'
```

A blank setting uses the default. An empty JSON object disables all tools. A configured map denies unlisted subjects. Both model binding and execution check the allowed names. Unknown names, writes, arbitrary URLs and commands have no execution path. Permission changes govern future calls. Previously saved results remain in the owner's history.

Each chat turn permits up to three rounds of tool selection and six calls in total. A fourth model response may provide the final answer. The service rejects an over-budget batch and reports limit_exceeded. Each read has a one-second wait limit. A timed-out read may finish in the background, occupying one of four worker-local slots until it returns. Saturation returns timeout. Model calls use the separate BMF timeout and retry settings. Allow for multiple calls when configuring server deadlines.

## Verify

Run `.venv/bin/python -m unittest tests.test_ai_tools` for direct checks, simulated selections and an intercepted SDK exchange. Run `scripts/check-ai-chat.sh` for disposable PostgreSQL persistence and replay checks. Neither needs live BMF access.

For a live check, send "What is 17 times 23?" to chat and inspect tools_used for a calculator result of 391. Try "Check health, liveness and readiness together" and check all three summaries. Actual selection depends on the deployment and question. Live requests can incur usage.
