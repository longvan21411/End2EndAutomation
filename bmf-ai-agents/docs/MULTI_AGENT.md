# Multi-agent probe questions

Phase 09 extends the [existing chat workflow](WORKFLOWS.md). The planner, research, API, tool, reviewer and response roles are Python functions in one checkpointed LangGraph turn. The probe workflow uses deterministic checks and exact document excerpts. It makes no model calls. Other chat turns retain their existing BMF, retrieval, MCP and approval paths.

## Run a combined check

Follow [chat setup](CHAT.md) and [RAG setup](RAG.md). Apply migration 005 before serving requests. To search the repository README, include the individual subject in AI_REPOSITORY_READERS and restart the workers. Grant health, liveness and readiness in [tool permissions](TOOLS.md) if using an explicit map. The default grants all three local reads.

```sh
.venv/bin/python -m services.ai_agent.migrate
.venv/bin/python -m services.ai_agent.index_repository README.md
```

Send POST /api/ai-agent/chat with an individual bearer token and your session ID.

```json
{
  "session_id": "00000000-0000-0000-0000-000000000001",
  "message": "Show deployment documentation from the README and check all three live probes."
}
```

The answer should include numbered quotes with matching citations and three separate observations. Review tools_used and issues even when status is completed. An unavailable or inaccessible document yields missing_evidence. A failed check has a null result and a call ID in issues.

| Requested probe | In-process GET | Required HTTP code | Required JSON status |
| --- | --- | --- | --- |
| health | /healthz | 200 | healthy |
| liveness | /livez | 200 | alive |
| readiness | /readyz | 200 | ready |

These calls use the running Flask application through WSGI with fresh requests. They measure the current worker. External ingress, database connectivity and BMF availability remain unchecked. URLs supplied in probe questions are unsupported.

## Routing and recovery

- The English planner recognizes named probes, route names and all three probes together. Try “Explain readiness”, “Check /livez now” or “Explain readiness and check its current status”. An unsupported probe such as “Check the database” requests clarification. Explicit approval actions take precedence.
- Research, API and optional lookup run in the same graph step. Append “Also look up item 2” or “Also look up product 1” to request one independent lookup. Products require [MCP access](MCP.md). Each role writes a distinct result. The reviewer runs once after the selected roles finish.
- Research uses up to three searches under existing source permissions. Deployment questions target deployment text. Up to three candidate references and excerpt digests are retained. Review matches each reference, locator and digest against its current authorized PostgreSQL chunk. Response checks again before quoting. Historical answers retain quotes under the [retention policy](DATA_MODEL.md).
- The API role runs at most three one-second reads. The tool role uses registry permissions and existing timeouts. Review requires both expected probe values and current permission. A failed observation cannot establish service health. Successful observations survive missing evidence, denied calls and other probe failures.
- GET /api/ai-agent/workflows/{id}/history returns role, step, outcome, duration_ms and usage. Deterministic roles report zero tokens. Model-backed roles report provider usage when available. Older events and unavailable counts can be null. A completed idempotent replay returns the saved observation. Submit a new turn to refresh it.

Run `.venv/bin/python -m unittest tests.test_ai_team.TeamTests` for routing and reviewer checks. Run `scripts/check-ai-rag.sh` for disposable PostgreSQL, Chroma, MiniLM, concurrent scheduling, live in-process checks, partial failures and replay. Run `RUN_MCP_CATALOG=1 scripts/check-ai-chat.sh` for workflow recovery, usage and real catalog checks.

## Domain specialists

The [agent roadmap](AGENT_ROADMAP.md) extends the original team with seven optional [read-only roles](AGENT_GROUPS.md#read-only-domain-assistance). LangGraph invokes one domain node after planning for an eligible domain request. It uses the same session history, permission-filtered retrieval, BMF client, reviewer, response and token meter. Independent probe and lookup branches retain their existing parallel execution. Only registered Python modules provide behavior. Managed profiles grant skills by ID and cannot upload executable code.
