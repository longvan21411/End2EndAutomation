# React/Node.js execution evidence

Apply migration 031 and restart API processes and worker schedulers. Open the React/Node.js disclosure in each view. Select an accessible project, inspect the record details and use Refresh evidence to query again. Where a workflow is selected, clear **Selected workflow only** to see standalone operations. A workflow using a different specialist can legitimately have no React/Node.js records.

| Surface | Evidence |
|---|---|
| Agent activity | LangGraph attempts with skill, message sequence, history count, answer length, citations, duration and outcome. API analyses and queued jobs include revision and identifiers. |
| Agent Traceability | Match workflow_id, session_id and prompt_sequence with the prompt and saved messages above. Inspect reviewer outcome, action and decision if one exists. Repository calls carry request_id, revision, finding count and optional run_id. |
| Agent tokens | All-time or workflow-scoped BMF and MiniLM calls for this role, grouped by provider with measured totals and missing reports. Inspect job timing separately. Use the existing ledger for document and Git indexing charges. |
| System logs | The current Information, Debug, Error and Unknown selection filters the React/Node.js list. Export filtered evidence re-queries permissions and downloads the current page. No raw prompt, answer, source, diff, command output, credentials or action arguments are included. |
| System status | Parser smoke test, timestamp of last worker poll for granted skills, scoped queue, expired leases and cleanup flags. A poll within five minutes is recent. This establishes scheduler activity only. Inspect actual outcomes for environment health. Existing database, retrieval and Git checks remain alongside it. |
| Documents | Assigned source, version, review state, timestamps, indexing outcome, chunk count and actual embedding tokens. Retired sources remain identifiable. |
| Data Explorer | Inspect authorized relational execution metadata. Use the existing Git and document projections for index status, revision keys and permitted ChromaDB metadata. Raw job and lesson tables remain restricted. |

## Correlation and boundaries

In Agent Management, set **Related Chat workflow ID (optional)** before running a code analysis, browser job or suite action to associate it with an earlier specialist turn. API clients can send X-AI-Workflow on the analysis, test, patch and browser submission endpoints. The workflow must belong to the caller and the same User Agent and contain a React/Node.js event. This is an explicit association, not an assertion that Chat executed the job. Unlinked operations keep their own request IDs. Read-only views and polling do not create extra model calls.

POST `/api/ai-agent/react-node/monitor` with view activity, trace, tokens, logs, status, documents or explorer. Optional fields are project, workflow_id, levels and offset. Records are limited to the newest 200 workflow attempts and 200 repository operations per projection, paged in twenties. Documents page in tens. Metered totals use the complete selected scope. Current project configuration, repository assignments, revision of the access policy and effective grants bound repository visibility. The API logs accepted operations. Failed submissions before authorization remain in the existing access logs. Expired job artifacts cannot be recovered from correlation records.

## Reconciliation

The [monitor query](../../../services/ai_agent/agents/web_monitor.py) counts one row per usage_id with usage_source provider or local. It joins workflows and sessions only by their owner-scoped keys. It never adds event summaries or joins usage to findings or jobs. Each reported failed call contributes its measured tokens once. A missing amount increases the missing count. Local zero-cost step markers and historical estimates are excluded. Compare the same owner, project, workflow and role in the token ledger before comparing totals. Queue API duration and runner elapsed milliseconds are distinct. Replayed submissions can have multiple request IDs for the same run_id. Group by run_id for compute accounting.

The disposable replay fixture reports a single BMF call with 10 tokens. With two additional failed ledger records, one reporting 7 and one missing usage, the measured total is 17 over three calls. The retry fixture records attempt 1 timeout and attempt 2 ok. A linked project trace contains a web_review event and a partial profile operation under the same workflow. Revoking repository access removes the operation from subsequent reads. These are test observations only.
