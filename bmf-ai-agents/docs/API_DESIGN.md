# AI Agent HTTP contract

Prefix `/api/ai-agent`. Phase 02 implements GET /status and POST /infer with [single-identity bearer access](BMF.md). Phase 03 adds [sessions and chat](CHAT.md). Phase 05 adds [document management and search](RAG.md). Phase 07 implements [workflows and approval](WORKFLOWS.md). Phase 08 adds [MCP discovery](MCP.md). Phase 09 adds [multi-agent probe questions](MULTI_AGENT.md) through POST /chat. Phase 10 serves the [web workspace](WEB.md) at /ai/. Renames use the approval workflow. Existing platform endpoints remain unchanged. See [architecture](ARCHITECTURE.md) and [storage](DATA_MODEL.md).

## Common rules

- Authenticate every route with a verified application identity. Select the production provider before enabling access. A fixed local identity requires explicit development mode. Never accept an owner or role from the body. Enforce owner scope on every lookup, including nested resources, search and checkpoints.
- Use JSON except multipart upload. Validate with strict schemas, reject unknown fields and blank required text. Proposed defaults are 8,000 characters per prompt or query, 120 per title, 20 MiB per file, UUID identifiers and UTC ISO 8601 timestamps. Validate upload content as well as extension. Use configured extraction limits.
- Lists return an items array and nullable next_cursor. Use opaque cursor and limit parameters, default 20 and maximum 100. Return a server-generated X-Request-ID and Cache-Control no-store. Successful reads and actions return 200 unless specified.
- For chat and approval submissions accept Idempotency-Key scoped to caller and operation. Replay the stored result for the same key and body. A changed body with that key returns 409. Reject concurrent turns on a session with an unfinished workflow.

See [operations](OPERATIONS.md) for per-worker write limits, request size ceilings and Retry-After.

## Inference and chat

| Method and path | Request | Success |
| --- | --- | --- |
| GET /status | No body | Service state and named component states for BMF, PostgreSQL, Chroma and MCP. Distinguish unconfigured, unchecked, available and unavailable. No secrets. |
| POST /infer | prompt | answer, model and nullable usage. Stateless. Missing BMF configuration returns 503. |
| POST /sessions | Optional title | 201 with session_id, title, created_at and updated_at |
| GET /sessions | Pagination | Owned sessions ordered by latest update |
| GET /sessions/{id} | Pagination for messages | Session fields, chronological messages and next_cursor |
| POST /chat with rename_session | Explicit title change request | 202 pending owner approval |
| DELETE /sessions/{id} | No body | 204 after purge or 202 while cleanup is pending |
| POST /chat | session_id, message, optional use_documents, source, top_k and action | Completed turn or 202 with pending approval |

A message includes message_id, role, content, created_at, citations and tool summaries. An example completed turn after Phase 07 follows.

```json
{
  "session_id": "bb2be65f-8336-4d41-b8b0-ae91f7b03705",
  "message_id": "c2421605-f25d-4b82-8d94-ee1c6be17dab",
  "workflow_id": "f583d092-4b0b-47cc-92ac-3f705723e474",
  "status": "completed",
  "answer": "Use GET /metrics.",
  "citations": [{
    "document_id": "dda8f1a3-a199-4ef0-a994-82d9637e4a99",
    "revision": 1,
    "chunk_id": "page1-part0",
    "source": "platform-guide.pdf",
    "page": 1
  }],
  "tools_used": [],
  "issues": []
}
```

Phase 04 supports [read-only tools](TOOLS.md) in chat. Each tools_used entry has a server-generated call_id, name, status and result. The result is null on failure. Status values are ok, not_found, invalid_arguments, denied, timeout, failed, unavailable, unverified and limit_exceeded. The issues array lists each unsuccessful call_id and its status as code. A combined probe question can also return missing_evidence without a call ID. Usage sums model requests when all calls report counts, otherwise it is null. Idempotent replay returns the saved summaries.

New chat turns return a workflow_id. Pre-migration replies can still have a null workflow_id. Use empty arrays for absent evidence and tools. Each tool summary contains call_id, name, status and a sanitized result. Report partial failures in issues. Unsupported factual questions return a completed answer acknowledging the evidence gap.

## Personal memory and search traces

Phase 06 adds [routing and memory](AGENTIC_RAG.md). Chat accepts source values auto, knowledge, repository, chat_memory and lessons_learned. The retrieval object includes source and a searches array with query and references for up to three rounds. Personal references include kind, session_id and message_id. Only documents can supply citations.

| Method and path | Request | Success |
| --- | --- | --- |
| GET /memory | No body | enabled for the caller |
| PUT /memory | enabled boolean | enabled and pending, 202 if synchronization remains pending |
| POST /memory/entries | message_id, kind (chat_memory or lessons_learned), approved set to true | message_id, kind and pending, 202 if synchronization remains pending |

Memory requires opt-in and a completed user message of at most 500 characters. Disabling it purges both personal indexes. Deleting a session removes linked entries. Run the [recovery command](AGENTIC_RAG.md#deletion-and-recovery) for pending cleanup.

## Knowledge

Multipart uploads use one field named file. The owner can replace a document by uploading changed content with the same filename (200). Repository writes and deletion use only the operator command. Reindex takes no body. Search returns a matches array. Citation fields include document_id, revision, source, chunk_id and page or line_start and line_end. Chat citations also carry the numeric reference used in the answer.

In chat, use_documents=true requires document evidence. False bypasses retrieval. Omit the flag for automatic routing. General document searches can fall back to ordinary chat. Explicit sources require evidence. The top_k range and default match search. A replay keeps the original answer and omits citation links that are no longer accessible.

| Method and path | Request | Success |
| --- | --- | --- |
| POST /documents | Multipart file, PDF, Markdown or plain text | 201 indexed document or 200 existing identical document |
| GET /documents | Pagination | Accessible document summaries |
| GET /documents/{id} | No body | Document summary including indexing status and safe error if any |
| POST /documents/{id}/reindex | No body | Updated summary after rebuilding from stored original |
| DELETE /documents/{id} | Upload owner | 204 or 202 with cleanup pending |
| POST /search | query, optional top_k from 1 to 20, default 4 | matches with excerpt, distance and citation. Empty array on no evidence. |

Summaries include document_id, source, revision, status, chunk_count and updated_at. Use one-based PDF pages or line ranges for text. Restrict repository ingestion to an operator command and approved paths. Keep personal memory out of document search. For 202 deletion return resource_id and status deleting. Repeat DELETE to check cleanup. Hide removed data from reads immediately.

## Workflows and integrations

POST /chat accepts an explicit action object with operation rename_session and arguments containing title. The action takes precedence over ordinary chat. It targets only the current session and always requires approval. See the [setup and walkthrough](WORKFLOWS.md). Allowed statuses are running, awaiting_approval, completed, rejected and failed. MCP discovery requires an individual credential.

| Method and path | Request | Success |
| --- | --- | --- |
| GET /workflows | Optional status and pagination | Accessible workflows, including pending reviews |
| GET /workflows/{id} | No body | workflow_id, session_id, status, current step, issues and pending action or final result |
| GET /workflows/{id}/history | Pagination | Ordered events with timestamp, role, step, duration_ms, outcome and nullable token usage |
| POST /workflows/{id}/approve | action_id, optional comment | Resume once. Return chat result or next 202 pause |
| POST /workflows/{id}/reject | action_id, optional comment | workflow_id and status rejected |
| POST /workflows/{id}/retry | Empty body | Continue a running workflow from its last checkpoint |
| GET /mcp/servers | No body | Permitted server names and availability |
| GET /mcp/tools | No body | Permitted tool names, descriptions and input schemas |

A 202 pause returns workflow_id, session_id, status awaiting_approval and pending_action with action_id, operation and sanitized arguments. Require ownership and the approver permission for decisions. Bind the decision to the exact stored arguments. Changed actions need a new approval. Return 409 for stale, duplicate or terminal decisions except identical idempotent replays. Never return raw checkpoints, credentials or internal model reasoning.

## Errors

```json
{"error":{"code":"invalid_request","message":"message must contain text","request_id":"req-42","retryable":false}}
```

Use 400 for invalid fields, 401 for missing identity, 403 for prohibited operations, 404 for absent or inaccessible objects, 409 for state conflicts, 413 for size limits, 415 for unsupported content and 429 for rate limits. Use 502 for malformed upstream results, 503 for unavailable dependencies, 504 for timeouts and 500 for unexpected failures. Return safe details and correlate logs by request ID. Retry transient operations only when replay is safe.
