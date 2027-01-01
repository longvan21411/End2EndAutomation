# AI Agent HTTP contract

[Design knowledge import and search](ui-ux-agent/KNOWLEDGE.md) are available under `/api/ai-agent/agents/{identifier}/ui-ux/knowledge`. See [source inspection](ui-ux-agent/INSPECTION.md) and [accessibility audits and manual reviews](ui-ux-agent/ACCESSIBILITY.md) for additional operations. The [UI/UX evaluation guide](ui-ux-agent/EVALUATION.md) covers responsive and journey scenarios, visual baselines and sandboxed design previews.

The [UI/UX workspace](ui-ux-agent/EVALUATION.md#management-workspace) provides scoped audit history, disposition and export. See [design decisions](ui-ux-agent/KNOWLEDGE.md#reviewed-project-decisions) and [monitoring](ui-ux-agent/ARCHITECTURE.md#monitoring-and-reporting) for project lessons and workflow correlation.

Prefix `/api/ai-agent`. Phase 02 implements GET /status and POST /infer with [single-identity bearer access](BMF.md). Phase 03 adds [sessions and chat](CHAT.md). Phase 05 adds [document management and search](RAG.md). Phase 07 implements [workflows and approval](WORKFLOWS.md). Phase 08 adds [MCP discovery](MCP.md). Phase 09 adds [multi-agent probe questions](MULTI_AGENT.md) through POST /chat. Phase 10 serves the [web workspace](WEB.md) at /ai/. Renames use the approval workflow. Existing platform endpoints remain unchanged. See [architecture](ARCHITECTURE.md) and [storage](DATA_MODEL.md).

## Common rules

- Authenticate every route with a verified application identity. Select the production provider before enabling access. A fixed local identity requires explicit development mode. Never accept an owner or role from the body. Enforce owner scope on every lookup, including nested resources, search and checkpoints.
- Use JSON except multipart upload. Validate with strict schemas, reject unknown fields and blank required text. Proposed defaults are 8,000 characters per prompt or query, 120 per title, 20 MiB per file, UUID identifiers and UTC ISO 8601 timestamps. Validate upload content as well as extension. Use configured extraction limits.
- Lists return an items array and nullable next_cursor. Use opaque cursor and limit parameters, default 20 and maximum 100. Return a server-generated X-Request-ID and Cache-Control no-store. Successful reads and actions return 200 unless specified.
- For chat and approval submissions accept Idempotency-Key scoped to caller and operation. Replay the stored result for the same key and body. A changed body with that key returns 409. Reject concurrent turns on a session with an unfinished workflow.

See [operations](OPERATIONS.md) for per-worker write limits, request size ceilings and Retry-After.

## Browser connection

The workspace sends an individual bearer token and a random X-AI-Tab header (32 lowercase hexadecimal characters) to POST /web-session. A 204 response sets a signed HttpOnly, SameSite=Strict session cookie scoped to /api/ai-agent. The browser sends the matching header with the cookie on subsequent requests. The signature expires after eight hours and becomes invalid if the configured individual token changes. DELETE /web-session returns 204 and clears the cookie. Existing bearer clients need no changes.

## Inference and chat

| Method and path | Request | Success |
| --- | --- | --- |
| GET /status | No body | Service state and named component states for BMF, PostgreSQL, Chroma and MCP. Distinguish unconfigured, unchecked, available and unavailable. No secrets. |
| GET /monitor | Individual identity, no parameters | checked_at and checks for postgresql, chroma, documents, minilm and bmf. Each check reports state and nullable ms. Component failures return individual states within HTTP 200. BMF configuration validation makes no inference call. When available, agents.registered and agents.available report system roles and visible assistants. |
| POST /infer | prompt | answer, model and nullable usage. Stateless. Missing BMF configuration returns 503. |
| GET /agents | Individual credential | System versions, role-qualified skills, read, index and write effects, approval requirements and authorized [user profiles](AGENT_GROUPS.md) with version and execution limits. Specialist skills reference shared JSON schemas in `skill_schemas` through `arguments` and `result` and report timeout, search and attempt ceilings. Review descriptors include `dispatch=review`, `schema_version` and `available`. Each system entry separates discovery-only `unavailable_skills` from assignable skills. These declarations have zero execution limits and cannot be assigned or dispatched. See profile skills for grants. Project profiles include `available_sources`, the assigned, permitted scopes with indexed revisions accessible to this account. |
| POST /agents/{id}/react-node/profile | Individual subject with web review, Git tree and file grants | [Inspect a project](react-node-agent/PROJECT_PROFILES.md) using a repository UUID, optional ref, expected revision and up to three authorized evidence requests. Returns scoped static findings, timestamps, limitations and the pinned commit. |
| POST /agents/{id}/react-node/browser_debug | Individual subject with browser, API contract, Git tree and file grants plus approved build | [Queue chat-v1](react-node-agent/BROWSER_DEBUG.md) with repository, SHA, trace ID and operation UUID. Returns 202. |
| POST /agents/{id}/react-node/browser_debug/{run_id} | Run owner in the project | Request status, cancel or artifact. Evidence requires current access and matching configuration and revision. |
| POST /agents/{id}/react-node/{review} | Named skill, assigned Git tree, file and diff access | [Change review](react-node-agent/REVIEW_AND_VERIFICATION.md#change-review) via code_review, architecture_review or react_performance. |
| POST /agents/{id}/react-node/{preview} | Named grants and approved test target | [test_generation](react-node-agent/REVIEW_AND_VERIFICATION.md#test-generation-and-execution) or [patch_generation](react-node-agent/REVIEW_AND_VERIFICATION.md#patch-generation-and-verification) for a confirmed regression. |
| POST /agents/{id}/react-node/{job} | Authorized project and reviewed digests | Queue test_execution or patch_verification. Returns 202. Append /{run_id} to POST status, cancel or artifact as the owner. |
| POST /agents/{id}/react-node/{skill} | Individual subject with the requested skill and Git tree and file grants | [Analyze a pinned snapshot](react-node-agent/PROJECT_PROFILES.md#static-analysis-at-a-pinned-revision). Use `typescript_analysis` for syntax or `dependency_analysis` for dependency and consumer edges. The [React](react-node-agent/REACT_ANALYSIS.md) and [Node.js and Express](react-node-agent/NODE_ANALYSIS.md) reports also use this route. [Trace client requests](react-node-agent/API_TRACING.md) with `api_contract_review`. Server joins require `express_route_analysis`. Same request fields as profile. |
| GET /agents/management | Individual credential | Registry metadata, own usage, per-assistant session_count and latest ten executions per agent. System roles include dependencies, required_skills and project_skills. Each visible profile includes `effective_skills` filtered by selectability, repository permission and the caller’s tool allowlist. Execution still enforces resource access and approvals. Editors receive managed profile fields and revision numbers. |
| GET /agents/{id}/git/sources | Individual credential, selectable profile with `git_review` | Paginated authorized inventory, first chunk locator, latest review and active index status. General uses permitted personal and repository documents. Project profiles require matching assignments and source permissions. |
| POST /agents/{id}/git/sources/{document_id}/review | Agent administrator with the same source access | Record `revision`, `topic` from the profile’s `git_topics` and `steward` for a ready revision. Returns 204, 409 on stale or repeated review, 404 for inaccessible documents and 403 for denied profile or administrator access. |
| GET /agents/{id}/git/repositories/{uuid}/index | Selectable profile, assigned subject, current and saved `git_repository_index` grants and source or configuration access | Up to 60 current-policy jobs, prioritizing running and ready snapshots. Includes ref, SHA, counts, timestamps, versions, measured tokens and safe errors. |
| POST /agents/{id}/git/repositories/{uuid}/index | Same grants plus agent administrator | Send `{"ref":"main"}` for an allowed ref. Returns job_id and reused. Denied access returns 403, concurrent indexing 409 and unavailable snapshots 503. |
| POST /agents/{id}/git/repositories/{uuid}/sync | Assigned administrator with both current and saved indexing and sync grants. Scheduling also requires AI_SCHEDULED_SUBJECTS. | Supply ref and action (status, run, schedule, disable or cancel). Send minutes (15–1440, default 60) for schedule and sync_id from status.last for cancel. Status returns live and published heads, freshness, latest attempt, last_success and schedule. Run returns sync_id, job_id and reused. Busy returns 409. See [sync setup](WEB.md#synchronize-git-sources). |
| POST /agents/{id}/git/repositories/read | Active profile skill, repository skill and subject grants | Send skill and optional repo, ref, path, start and limit. Use the returned revision with next_offset as offset for later pages. Echo snapshot for refs and base_revision for releases. Moved heads require a new read. |
| POST /agents/{id}/git/repositories/read (indexed search) | Assigned account and matching profile and policy grant for `git_code_search`, `git_symbol_search` or `git_architecture_analysis` | Supply `skill`, `query` (1–500 characters), optional `repo`, `ref`, exact file `path` and `limit` (capped at 5). Returns repository, ref, revision, summary, warning and items with text, path, inclusive lines, definitions, imports and vector ID. Reopen with the saved revision and matches. Missing current index or invalidated evidence returns 409. Access denial or a moved pinned revision returns 403. |
| POST /agents/{id}/git/repositories/read (comparison) | Current and saved comparison skill, history, content, ref and path permissions | Send `git_branch_compare`, `git_diff_analysis` or local `git_conflict_analysis` as skill, explicit base and ref, optional repo, path and limit. Returns both endpoint SHAs, snapshot, counts, inspected items and coverage warnings. Resubmit base_revision, revision and snapshot to pin the result. Unsupported provider returns 400, denied access or moved pins return 403. See [comparison limits](WEB.md#compare-git-refs). |
| GET /agents/{id}/git/repositories | Selectable Git profile and explicit account assignment | Paginated policies. Only assigned administrators see locators, credential aliases and recent revisions. |
| POST /agents/{id}/git/repositories/{test,save} | Assigned agent administrator | Resolve the approved default branch. Only save persists. Include repository_id and revision together to update. Conflicting locators return 409. |
| GET /agents/{id}/monitor/sessions | Individual credential | Caller-owned sessions across versions of a selectable agent. Supports limit and cursor. |
| GET /agents/{id}/monitor/workflows | Individual credential | Caller-owned workflows for this agent with prompt previews, roles and status. Supports limit and cursor. |
| GET /agents/{id}/monitor/tokens | Individual credential | Workflow ledger totals grouped by System Agent and provider for this account and agent. Excludes standalone indexing. |
| GET /agents/{id}/versions | Agent administrator | Saved revision metadata, newest first. Supports limit and cursor. Includes enabled state, editor, change time, operation and restore source. |
| GET /agents/{id}/versions/{revision} | Agent administrator | Saved profile, enabled state and recorded System Agent versions for comparison. Returns 404 for a missing revision. |
| POST /agents/{id}/restore | Agent administrator | Submit the current integer `revision` and earlier integer `target`. Returns the new revision and `restored_from`. The server reads the saved settings and revalidates them. Invalid targets return 400, unavailable profiles or sources return 403 and concurrent updates return 409. |
| POST /agents/playground | Agent administrator | Run one metered prompt with a required Idempotency-Key. See [Playground](AGENT_GROUPS.md#agent-playground). |
| POST /agents | Agent administrator | Create a profile with `profile`, `enabled`, and `revision` set to 0. Returns 201. |
| PUT /agents/{id} | Agent administrator | Replace the managed configuration with the same ID and current revision. Returns 200, or 409 for a stale revision. Creation and updates reject inaccessible new document assignments, mismatched accessible document scopes, missing required roles and invalid skill selections. |
| POST /sessions | Optional title and agent_id (default general) | 201 with session_id, agent_id, configuration_version, title, created_at and updated_at. The configuration version is nullable for legacy sessions. Unavailable agents return 403. |
| GET /sessions | Pagination | Owned sessions ordered by latest update |
| GET /sessions/{id} | Pagination for messages | Session fields, chronological messages and next_cursor |
| POST /chat with scheduled_for | Individual scheduling grant, Idempotency-Key, timezone-aware due time and eligible specialist prompt | 202 with workflow_id, status, step and scheduled_for. See [worker setup](WORKFLOWS.md#scheduled-specialist-turns). |
| DELETE /workflows/{id}/schedule | Owner of a pending scheduled workflow | 204 after cancellation |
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
| POST /documents/official | Individual agent administrator with approved publisher, commit, path, hash, version, section and rights | [Import an official section](react-node-agent/KNOWLEDGE.md). Returns document detail and provenance. |
| POST /documents/{id}/retire | Owning agent administrator, JSON revision | 204 on retirement, 409 on revision conflict. Historical answers remain stored. |
| POST /documents | Multipart file, PDF, Markdown or plain text | 201 first revision or 200 replacement or duplicate. Identical content returns duplicate=true and the existing source |
| GET /documents | Pagination | Accessible document summaries |
| GET /documents/{id} | No body | Document summary including indexing status and safe error if any |
| POST /documents/{id}/reindex | No body | Updated summary after rebuilding from stored original |
| DELETE /documents/{id} | Upload owner | 204 or 202 with cleanup pending |
| POST /search | query, optional top_k from 1 to 20, default 4 | matches with excerpt, distance and citation. Empty array on no evidence. |

Summaries include document_id, source, revision, status, chunk_count, embedding_tokens and updated_at. embedding_tokens counts non-padding MiniLM inputs after truncation across all chunks of the active revision, including special tokens and repeated overlap. Older revisions have null until reindexed. Duplicate uploads return the saved count and use no additional tokens. Upload, reindex and individual document responses also include preview, the first three saved chunks of the active revision in ordinal order. Each entry contains a zero-based ordinal, plain text excerpt and locator. Lists omit previews. A failed replacement can retain an earlier searchable revision. Use one-based PDF pages or line ranges for text. Restrict repository ingestion to an operator command and approved paths. Keep personal memory out of document search. For 202 deletion return resource_id and status deleting. Repeat DELETE to check cleanup. Hide removed data from reads immediately.

## Workflows and integrations

POST /chat accepts an explicit action object with operation rename_session and arguments containing title. The action takes precedence over ordinary chat. It targets only the current session and always requires approval. See the [setup and walkthrough](WORKFLOWS.md). Allowed statuses are running, awaiting_approval, completed, rejected and failed. MCP discovery requires an individual credential.

| Method and path | Request | Success |
| --- | --- | --- |
| GET /system-logs/{workflow_id} | Individual user, no body | Workflow ID, status and chronological items combining up to 200 recent Flask POST logs for this workflow, pending or legacy traces, message save times and up to 100 LangGraph events. Each item includes source, level, message and timestamp. |
| GET /traces | Optional selected request ID | Up to 200 recent access records for the individual caller, selected ID and up to 100 ordered workflow events. The default selection follows the latest linked workflow POST. |
| GET /workflows | Optional status and pagination | Accessible workflows, including pending reviews, prompt preview (240 characters) and distinct recorded agent roles |
| GET /workflows/{id} | No body | workflow_id, session_id, status, current step, issues and pending action or final result |
| GET /workflows/{id}/history | Pagination | Ordered events with timestamp, role, step, duration_ms, outcome, nullable token usage and nullable agent_io with input and output objects |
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

## Read-only Data Explorer

`POST /api/ai-agent/data/explore` accepts an individual credential and a JSON query. The request body keeps search text out of URLs. The API applies the AI rate limit and performs inspection inside a read-only PostgreSQL transaction. Explorer requests are excluded from the rolling AI trace feed. No raw SQL or mutation endpoint is available.

| Mode | Request fields | Result |
| --- | --- | --- |
| catalog | none | application tables and collections, scoped counts, ChromaDB availability and administrator flag |
| rows | database (postgres or chroma), name, optional namespace, page (zero based), size (10/25/50/100), search, column, exact, sort, desc | rows, permitted fields, filtered total, SQL structure and constraints where applicable |
| flow | id of workflow or message | saved prompt, reply metadata, events, retrieval evidence, checkpoint count, API responses |
| integrity | id of document | original checksum and vector consistency for the active revision |
| similar | database chroma, name, prompt or vector ID | up to ten authorized nearest matches with distances |
| audit | database chroma, name, page, size | administrator-only unlinked IDs in a raw ChromaDB batch |

Set `AI_EXPLORER_ADMINS` to comma-separated individual subject names only for trusted operators who need cross-user data access. Empty by default. Approval permissions do not grant explorer administration. Administrators can view approved projections of internal tables. Neither role can read serialized checkpoint payloads, action arguments, workflow drafts or idempotency keys through the explorer. Add new record projections and scope checks in `storage/explorer.py` before allowing newly discovered objects.

## Agent token reports

Both endpoints require an individual account and scope reads to its owner, including for Data Explorer administrators. Polling does not enter the rolling request feed. The [report implementation](../../services/ai_agent/storage/token_report.py) uses one filtered source for dashboard aggregates, drill-down and exports.

| Method and path | Behavior |
| --- | --- |
| POST /tokens/report | Accepts a JSON object. Returns separate provider totals, role and model breakdowns, active days, hourly totals, ten highest consuming prompts per provider, model options and 25 recent records per page. |
| GET /tokens/workflows/{id} | Accepts a workflow or linked message UUID. Returns the saved prompt, answer, status, attempts, ordered events, usage rows and request references. Returns 404 for inaccessible workflows. |

Optional filters are inclusive UTC dates `start` and `end`, `role`, `model`, `provider` (BMF or MiniLM), `session` UUID, workflow `status` and `availability` (measured, unavailable, step or historical). Omit filters to include all values. Use zero-based `page`. Set `prompts` to true to also return a page of grouped turns. Agent execution counts use distinct event IDs. Call coverage excludes historical aggregates and local steps.

Set `export` to true for usage metadata only. Each response contains up to 1,000 rows. Pass the returned `after` pair unchanged to request the next batch with the same filters. Stop on null. CSV formatting and JSON file creation happen in the browser.

The document list includes matching project names in `projects` and stable IDs in `project_ids`. Both fields are limited to the caller’s available profiles with a matching source skill. Document access checks apply before either field is populated.

## Playground requests

Send `agent_id` and `prompt` (1–8000 characters) to `POST /api/ai-agent/agents/playground`. For an editable profile, optionally send `draft` with the same `profile`, `enabled` and `revision` fields used to save. Set `creating` to true and `revision` to 0 for a new profile. Omit the draft to run an enabled, authorized saved assistant. A test never writes to `ai_user_agents`. Actions and schedules are rejected.

Use a new `Idempotency-Key` for each intentional test. Duplicate keys within the chat replay window and stale revisions return 409. Access violations return 403. An accepted test returns a run record with `session_id`, `workflow_id`, `configuration_version`, `created_at`, `elapsed_ms`, `step`, `status`, provider `usage` and retrieved document `evidence`. Check `status` and optional `failure` even on HTTP 200. Read the answer and recorded steps through the existing owner-scoped workflow detail and history endpoints.

Git repository reads support [pull and merge request skills](WEB.md#review-a-pull-or-merge-request). Supply positive integer `number`, `base` and `ref` for a single request. List pages use `ref` for the target and offsets in multiples of `limit`. Findings return severity, path, line, SHA and advice.

[Dependency and impact reads](WEB.md#trace-dependencies-and-release-impact) return consumer paths in `items[].chain`, outgoing edges in `dependencies`, candidate `tests` and bounded `unknown` locations. Impact includes endpoint `changes`, risk and both revisions. Both require a current head index.

Under `/agents/{id}/git/`, GET `lessons` for visible review history or `approved` for current passing evidence. POST `lessons` with document_id, revision, zero-based ordinal, consent true and optional supersedes UUID. POST `lessons/{uuid}` with action and a predefined reason. See [review controls](WEB.md#approve-git-lessons).

Administrator Git tests use POST `/agents/{id}/git/pin` with skill, repo UUID and ref, then POST `/agents/playground` with the full pinned prompt and idempotency key. GET or POST `/agents/{id}/git/evaluations` reads recent runs or executes the deterministic suite. POST requires a unique idempotency key. Reports are restricted to the current administrator, owner and accessible Git profile. See [testing](WEB.md#test-git-reads-and-evaluate-components).

POST `/git/monitor` accepts view (overview, status, documents or explorer), optional project (required for overview) and nonnegative offset. Repository views page four connections at a time. The API rechecks selectable profiles, saved skills, provider targets and subject assignments. Index metadata requires the indexing grant. See [monitoring definitions](WEB.md#monitor-git-operations).

## Managed Git approvals

The [managed operations](WEB.md#managed-local-actions) use the existing individual account and approver checks. Under `/agents/{id}/git` the repository policy accepts an optional `writes` array, empty by default.

- POST `actions` takes repository_id, skill and branch. Supply source for branch creation, stage, merge and local reviews. Supply message for commit, revert and local reviews. Comments require request_id. Returns the action UUID, deadline, digest, snapshot and transient patch.
- POST `actions/{action_id}` takes only digest and choice (approve, reject or reconcile). The action UUID is single-use. Changed state or expiry consumes approval without execution. Check the returned status. Replay or a blocked dispatch returns 409. Reconciliation only observes.
- GET `repositories/{repository_id}/actions` returns up to 25 personal actions and 20 permitted local reviews with up to 20 recent comments each.

Repository saves require each selected write skill in both the profile and deployment target. Writers must be named individually. Even an approver with that skill receives no write access on a read-mode assignment. The dispatcher reloads the profile after recording intent. A changed configuration consumes the action as stale.

[React/Node.js project memory](react-node-agent/PROJECT_MEMORY.md) describes explicit lesson submission, review, withdrawal, rollback and authorized retrieval under the selected User Agent.

The [React/Node.js dashboard](react-node-agent/DASHBOARD.md) exposes paginated, scoped knowledge, job metadata, workflow history and usage.

[React/Node.js monitoring](react-node-agent/MONITORING.md) documents POST /react-node/monitor, optional X-AI-Workflow correlation and current-scope evidence export.

[Private staging](react-node-agent/REVIEW_AND_VERIFICATION.md#private-staging) adds POST `stage` and `stage/{action_id}` under the React/Node.js project routes. The Git repository list exposes eligible staging_branches to authorized approvers.

GET and POST `/api/ai-agent/agents/{id}/react-node/evaluations` require an individual administrator with current web_review access. POST runs the fixed local component suite with an Idempotency-Key. Reusing a consumed key returns 409. GET returns up to ten personal project runs for this suite, newest first, with the latest cases and baseline comparison. [Live release scoring](react-node-agent/RELEASE.md) is offline.
