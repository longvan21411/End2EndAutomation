# AI Phase 10 — Web application

The [workspace](../WEB.md) at `/ai/` must use the [Flask API](../API_DESIGN.md) for all data access. Keep the React, TypeScript and Vite client responsive, keyboard accessible and usable with both themes. Maintain local and Docker startup instructions.

## Workspace requirements

| Area | Required behavior |
| --- | --- |
| Connection | Exchange an individual token for a signed HttpOnly cookie bound to the tab. Restore the connection and selected view on same-tab reload for up to eight hours. Keep the token out of browser storage. Require authentication after disconnect, expiry or token rotation. |
| Persistent chat | Support session creation, reopening, deletion and approval-based rename. Enter and Send must keep the conversation visible. Shift+Enter inserts a line break. Render safe Markdown, citations and sanitized tool summaries. Preserve the reply or original error if history refresh fails. Distinguish loading, empty results and errors. |
| Documents | Support upload from chat and Documents, search, preview, reindex and deletion. Keep repository documents read-only. Show the active revision, chunk count, timestamp and up to three located excerpts. Separate local MiniLM input tokens from BMF usage. Show zero new tokens for duplicates and unavailable counts for older revisions. Keep the previous searchable revision after a failed replacement. |
| Agent activity | Group workflows by initiating message. Show the prompt preview, saved reply when available, status, attempts and participation of all registered System Agents. Show ordered steps, outcomes, timing, reported usage and sanitized input/output snapshots where recorded. Support status filtering, live progress, approval, rejection and recovery of interrupted work. |
| [Agent tokens](../WEB.md#agent-tokens) | Show all registered roles, separate BMF and MiniLM totals, call coverage, filters, charts, refresh controls and per-role details. Link each prompt to the workflow and its saved data. Support scoped CSV and JSON exports. Distinguish local steps, missing measurements and historical aggregates. |
| Agent Traceability | Poll the latest 200 AI requests for the signed-in user every two seconds while active. Support sending a prompt, filtering, pinning and pausing. Connect the Flask request ID, HTTP outcome and duration to saved session and message timestamps, workflow status and LangGraph steps including parallel branches and retries. |
| System logs | Show a per-prompt timeline of Flask access records, message saves and workflow events. Refresh the selected timeline every three seconds unless paused. Persist independent Information, Debug, Error and Unknown filters. Allow inspection of individual entries and distinguish historical gaps from successful operations. |
| Log downloads | Export a workflow, trace, filtered request list or filtered prompt log as versioned JSON with a UTC timestamp. Omit prompt and reply text, approval arguments and search terms. |
| System status | Report application probes, PostgreSQL, ChromaDB, document storage, MiniLM, MCP and BMF separately. Show timing, last check, failures and unverified checks. Default to 30-second polling with manual refresh, interval selection and Off. Stop polling on exit. Only an explicit BMF test may send an inference request from this dashboard. |

## Data Explorer requirements

These five capabilities belong to Phase 10. Use the [read-only API](../API_DESIGN.md#read-only-data-explorer) and [storage map](../DATA_MODEL.md#data-explorer-storage-map).

1. **Discover stores.** List every non-system PostgreSQL table readable by the application, grouped by schema, and every collection returned by the configured ChromaDB default database. Show authorized row counts and linked vector counts. Mark restricted objects separately from empty ones. Keep SQL browsing available during a ChromaDB outage.
2. **Inspect real records.** Selecting a permitted table or collection must load its current records. Support column selection, sorting, exact or case-insensitive search, pages of 10, 25, 50 or 100 rows, record details, JSON and copying. Show SQL structure, keys and indexes. Restore the selection on reload and offer manual refresh or 15, 30 and 60 second polling.
3. **Follow saved data.** Distinguish foreign keys from application links. From a message or workflow, show the session, prompt save, ordered events, checkpoint count, reply save and linked API results. Show recorded retrieval dimensions, ChromaDB candidates and authorized PostgreSQL matches. Missing historical evidence must remain distinguishable from zero results.
4. **Verify indexing.** Link documents to chunks and vectors. Check original checksum, active revision, counts, vector IDs and 384-dimensional MiniLM embeddings. Show missing vectors, metadata and embedding values. Support similarity by vector ID or local text embedding. Restrict raw collection audits for unlinked IDs to administrators.
5. **Visualize and export.** Provide fullscreen inspection and chart summaries for the current page. Label the first two embedding components on scatter plots. Use the full vector for similarity. Export only visible columns of the current page to CSV or JSON. Protect CSV cells against spreadsheet formulas. Treat copied records and data exports as potentially private.

Enforce ownership and repository permissions on the server. Discovery alone grants no record access. Require reviewed fields and access rules for new objects. Reserve cross-user inspection for explicitly configured `AI_EXPLORER_ADMINS`. Approval rights alone grant no additional data access. Exclude arbitrary SQL, writes, serialized checkpoints, workflow drafts, action arguments and idempotency keys.

## Verification

Run the [browser checks](../WEB.md#browser-verification) with disposable storage. Use [workspace scenarios](../../../web/tests/workspace.spec.ts), [recovery scenarios](../../../web/tests/recovery.spec.ts) and [explorer tests](../../../tests/test_ai_explorer.py) as regression coverage. Verify the following outcomes on desktop and mobile where applicable.

- Reload a connected tab, submit with Enter and Send, reopen the saved chat and disconnect. Exercise denied access, interrupted workflows, approval and rejection, malformed citations and unavailable history.
- Index a PDF, repeat the upload and check the stored preview and token counts. Follow the document into its chunks and vectors, verify integrity and run similarity. Compare grid selection, chart scope and downloaded columns.
- Trace a prompt across activity, request history, logs and saved records using matching IDs. Check filtered log downloads for excluded text. Verify that a missing dependency leaves the other health results visible.
- Verify multi-call token totals, missing provider usage, replay, timeout and retry. Check prompt grouping, local embedding counts, deletion and filtered export privacy. Follow chat to token analysis and back on mobile and desktop.
- Use separate identities to check isolation, including direct record lookups and similarity. Verify restricted objects, administrator-only audits and unavailable ChromaDB separately from empty results.
