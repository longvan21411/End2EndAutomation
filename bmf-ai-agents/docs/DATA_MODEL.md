# AI Agent data model

[Migration 032](../../services/ai_agent/storage/migrations/032_design_guidance.sql) adds nullable `design` metadata to `ai_official_sources`. Migrations 033 and 034 add immutable project profiles and design reports. Migration 035 links encrypted screenshots to their profile and expiring job. Migration 036 attaches [manual accessibility reviews](ui-ux-agent/ACCESSIBILITY.md) to expiring inspection jobs. Migrations 037 and 038 add [baseline decisions and immutable design proposals](ui-ux-agent/EVALUATION.md). Baseline decisions retain history after the image handle is cleared. Proposals and review decisions cascade with their source job. See [source inspection](ui-ux-agent/INSPECTION.md).

Migration 039 adds consented [design lessons](ui-ux-agent/KNOWLEDGE.md#reviewed-project-decisions) and an index on published decisions. Migration 040 links finding dispositions to retained jobs. Migration 041 adds the optional owner-scoped workflow link and start time to jobs. Deleting a workflow clears its link. No token records are copied. See [monitoring](ui-ux-agent/ARCHITECTURE.md#monitoring-and-reporting).

Persistence contracts for the [API](API_DESIGN.md). PostgreSQL determines ownership, visibility and workflow state. Original files support rebuilding the knowledge index. ChromaDB is a derived search index.

## PostgreSQL

[Migration 029](../../services/ai_agent/storage/migrations/029_agent_jobs.sql) adds ai_agent_jobs for [isolated browser runs](react-node-agent/BROWSER_DEBUG.md). Each operation belongs to an owner, project, repository and skill. The row pins the Git SHA, policy scope, configuration, scenario digest and trace ID. It records the single attempt, lease, terminal status, cleanup and expiring sanitized JSON with its digest. [Test and verification jobs](react-node-agent/REVIEW_AND_VERIFICATION.md) reuse this table with trace ID zero. Verification jobs store the proposal in the initial artifact and retain it alongside the before and after matrix. This table is restricted in Data Explorer. The job API rechecks access before evidence delivery.

[Migration 028](../../services/ai_agent/storage/migrations/028_project_profiles.sql) adds `ai_agent_project_profiles`. A project/repository foreign key binds derived records to a Git connection. The owner, repository, ref and analyzer identify one replaceable cache entry. Reuse requires the same policy revision and scope digest, assistant configuration and SHA. The [profile service](react-node-agent/PROJECT_PROFILES.md) validates live access before serving data. Cached JSON excludes file bodies and optional Git results. Phase 05 stores [bounded syntax and dependency views](react-node-agent/PROJECT_PROFILES.md#static-analysis-at-a-pinned-revision) under separate versioned analyzer keys in this same table. No schema change is required.

[Migration 027](../../services/ai_agent/storage/migrations/027_official_sources.sql) adds `ai_official_sources` keyed by document ID and revision. Each approval stores publisher, compatibility version, pinned URL, section, usage rights, approving principal, retrieval and retirement timestamps, file and section digests. Join the document's active revision before use. Staging metadata alone grants no access. Document deletion cascades to these rows. No legacy document is automatically approved. See [official knowledge](react-node-agent/KNOWLEDGE.md).

[Migration 009](../../services/ai_agent/storage/migrations/009_prompt_logs.sql) stores workflow-linked POST access records in ai_prompt_logs. Each record retains the Flask log message with the route template, level, request ID, status, duration and optional error code. These rows cascade on workflow deletion independently of the rolling 200-request trace feed. Historical requests outside that feed cannot be reconstructed. System logs reads message timestamps and agent events from their existing tables.

The [Phase 07 migration](../../services/ai_agent/storage/migrations/004_workflows.sql) adds ai_workflows, ai_actions and ai_workflow_events. The workflow UUID is the LangGraph thread ID. The session and sequence identify the initiating message. Its adjacent assistant message holds the final reply. One partial unique index limits active work to one turn per session. A temporary draft lets recovery reuse a completed model result. Checkpoints hold bounded routing state and references. Events contain timing and outcomes. [Migration 005](../../services/ai_agent/storage/migrations/005_agent_usage.sql) adds nullable token usage per role execution. LangGraph manages its own tables through PostgresSaver.setup. Session deletion removes those threads and cascades application records in one transaction. See [workflow recovery](WORKFLOWS.md#recovery-and-retention).

The [Phase 06 migration](../../services/ai_agent/storage/migrations/003_memory.sql) adds ai_messages.retrieval and ai_memory_entries. Each entry records approval time, embedding version and a deterministic vector ID scoped by kind, owner and source message. Chroma stores vectors and keys. PostgreSQL holds the text and checks visibility before and after ranking. A pending write has ready=false. A null source message queues vector removal after session deletion or opt-out. See [memory recovery](AGENTIC_RAG.md#deletion-and-recovery).

The [Phase 05 migration](../../services/ai_agent/storage/migrations/002_documents.sql) adds ai_documents, ai_chunks and ai_revision_cleanup. Repository rows have a null owner and require explicit reader permission. Private uploads belong to a principal. Chroma stores vectors keyed by scope, document UUID, revision and ordinal. Each query filters to revision keys selected by PostgreSQL before ranking, then joins returned vector IDs back to active authorized chunks. Original filenames are labels only. Files use generated document UUIDs and revision numbers. The service stores the active SHA-256 digest, splitter settings, embedding version, text and locators in PostgreSQL. The cleanup table tracks staged and superseded revisions until the corresponding files and vectors are removed. See [recovery](RAG.md#limits-recovery-and-verification).

[Migration 011](../../services/ai_agent/storage/migrations/011_session_agents.sql) binds each session to a User Agent ID and configuration version. Existing sessions belong to General Assistant. See [Agent groups](AGENT_GROUPS.md).

The [Phase 03 migration](../../services/ai_agent/storage/migrations/001_chat.sql) implements ai_principals, ai_sessions and ai_messages. Messages carry JSON usage, citation and tool summary fields. Phase 04 writes sanitized tool summaries in ai_messages.tools_used with the completed reply and derives issues from their statuses. Provider IDs and raw arguments are excluded from the summaries. Chat replay compares the stored session and normalized message directly and uses the adjacent assistant sequence. Keys expire logically after 24 hours and clear on reuse or session deletion. Deletion cascades synchronously while all state is in PostgreSQL.

## Data Explorer storage map

Use these physical names in [Data Explorer](WEB.md#data-explorer). The [server projections](../../services/ai_agent/storage/explorer.py) define the fields and permissions available for each object.

| Question | PostgreSQL tables | Link or evidence |
| --- | --- | --- |
| Who saved the conversation? | `ai_principals`, `ai_sessions`, `ai_messages` | Follow owner and session IDs. The message sequence orders the turns. |
| Which steps ran? | `ai_workflows`, `ai_workflow_events`, `ai_actions` | Session and sequence identify the prompt. Workflow ID links events and decisions. |
| Which HTTP request triggered it? | `ai_request_traces`, `ai_prompt_logs` | Match request and workflow IDs across the rolling feed and retained POST records. |
| Was graph state saved? | `checkpoints`, `checkpoint_writes`, `checkpoint_blobs` | The workflow ID is the thread ID. Only metadata is exposed. |
| Where are document vectors? | `ai_documents`, `ai_chunks` | Match document ID and revision, then vector ID in `bmf_knowledge` or `bmf_repository`. [Migration 007](../../services/ai_agent/storage/migrations/007_embedding_tokens.sql) adds nullable embedding token counts. |
| Where are memories indexed? | `ai_memory_entries` | Follow the source message and vector ID to `bmf_chat_memory` or `bmf_lessons_learned` according to kind. |
| How many tokens did each agent use? | `ai_agent_token_usage` | Follow workflow and event IDs for model calls or document and revision for indexing. See [accounting](#agent-token-accounting). |
| Which maintenance records exist? | `ai_migrations`, `checkpoint_migrations`, `ai_revision_cleanup` | Record inspection requires explorer administrator access. |

ChromaDB collections appear as they are created. The navigator counts authorized PostgreSQL links. Integrity checks read the actual vectors. For searches that record storage evidence, each retrieval attempt can include `embedding_dimensions`, `chroma_candidates` and `postgres_matches` under `storage` in `ai_messages.retrieval`. Older replies can lack these counters.

## Logical design

The following design groups fields by concept. Some concepts share a physical table. For example, citations and tool summaries are stored on messages.

Use versioned migrations. Use UUID primary keys, UTC timestamps and foreign keys. Map verified issuer and subject to one internal owner ID. Derive ownership through parents or enforce matching owner IDs with composite foreign keys. Never use a client-provided session ID as proof of access.

| Relation | Key fields and constraints |
| --- | --- |
| principals | owner_id, unique issuer and subject pair, memory_enabled default false |
| sessions | session_id, owner_id, title, created_at, updated_at, deleted_at. Index owner and latest update |
| messages | message_id, session_id, sequence, role, content, model, nullable token counts, created_at. Unique session and sequence. Keep complete turns, limit context at read time |
| documents | document_id, owner_id, scope, source, content_hash, original_key, active_revision, status, safe_error, updated_at, deleted_at. Deduplicate active content within owner and scope |
| chunks | Primary key document_id, revision and chunk_id. Store unique vector_id, page or line range, ordinal and embedding version. Derive chunk_count from active revision |
| citations | message_id, position, source label, document_id, revision, chunk_id and locator. Resolve only accessible active evidence. Redact removed references |
| workflows | workflow_id, session_id, initiating message_id, unique thread_id, status, current step, budgets, nullable final message_id, timestamps. At most one active workflow per session |
| ai_request_traces | Migration 006 stores request ID, owner, optional session and workflow links, route template, method, timestamp, HTTP status and duration. The feed keeps the latest 200 requests per owner. Linked traces cascade on session deletion. Prompt previews are read from the original user message, limited to 240 characters. |
| workflow_events | workflow_id and sequence, step, agent role, outcome, duration, safe issue, timestamp |
| actions | action_id, workflow_id, operation, immutable argument snapshot, status, decision maker, comment and decision time. Only one transition out of pending |
| tool_calls | call_id, message_id, optional workflow_id and action_id, name, sanitized result, status, duration and unique execution key |
| request_keys | Unique owner, operation and idempotency key, request digest, result reference and expiry. Reauthorize before replay |
| memory_entries | entry_id, owner_id, kind, source message references, eligibility or approval, vector_id and deletion state |
| cleanup_jobs | job_id, owner_id, resource type and ID, storage keys, state and attempts. Survive parent deletion until external cleanup succeeds |

Use the PostgreSQL LangGraph checkpointer’s own versioned tables. Bind each thread to its workflow. Restrict resume and checkpoint deletion to the application. [Migration 008](../../services/ai_agent/storage/migrations/008_agent_io.sql) adds nullable ai_workflow_events.agent_io. Input and output objects contain selected fields from each node invocation. Failed nodes include the exception class only in the output. Raw messages, retrieved text, unrestricted tool arguments and results, and raw checkpoints stay out of these snapshots. Events follow the workflow’s ownership and cascade on deletion.

## Storage boundaries

| Store | Content | Visibility |
| --- | --- | --- |
| Persistent file volume | Originals under generated owner and document keys | Application only. Never resolve upload names as paths |
| bmf_knowledge | Uploaded document chunks | Owner only |
| bmf_repository | Approved repository excerpts | Authorized repository readers, curator writes |
| bmf_chat_memory | Eligible conversation excerpts | Opted-in owner only |
| bmf_lessons_learned | Approved lessons with provenance | Owner only unless explicitly curated for wider access |

Use separate named volumes for PostgreSQL, ChromaDB and originals. Keep databases internal or loopback-only. Use local all-MiniLM-L6-v2 for both passages and queries. Record the model and splitter version. Use deterministic vector IDs scoped by collection, owner, parent, revision and chunk or entry. Apply scope filters before search and recheck active IDs and authorization in PostgreSQL before sending evidence to BMF. Historical answers never qualify as verified sources.

## Lifecycle and failure recovery

1. **Indexing.** Validate the upload, store the original and record indexing status. Stage a new revision, upsert chunks, verify counts and atomically switch active_revision in PostgreSQL. Mark ready and queue old vectors for removal. Failed builds record failed status and leave any previous good revision searchable. Reconcile orphaned files and staged vectors after interruptions.
2. **Chat.** Serialize turns per session. Persist the user message before inference. Commit the assistant reply, citations and usage together. Index eligible memory only after commit. Retrieval defaults to three search attempts in agentic mode. Keep full history separate from the bounded prompt.
3. **Workflows.** Move from running to awaiting_approval, then running after approval or rejected after refusal. Other terminal states are completed, failed and cancelled. Persist the pending action and checkpoint before returning 202. Use a conditional update to claim a decision, recheck access and reconcile checkpoint state on restart. Never blindly repeat a tool call with an uncertain outcome.
4. **Deletion.** Mark inaccessible and enqueue cleanup in one transaction. Cancel pending work. Document deletion removes originals, vectors and chunk metadata and redacts citation links. Existing answers can retain quoted text until their session is deleted. Session deletion purges messages, linked memories, derived lessons, workflow records, checkpoints, tool results and replay data. Preserve independent source documents. Retry cleanup idempotently until complete.
5. **Retention.** Keep active documents and conversations until deletion or configured expiry. Opting out purges personal semantic memory. Set finite expiry for request keys, operational records, terminal checkpoints and backups before production. Confirm exact periods and whether source deletion must also purge historical answers with the data owner.
6. **Recovery.** Back up PostgreSQL and originals together, protect backup access and retain deletion records across the backup window. Restore into an isolated environment, reapply deletions, rebuild indexes and verify counts, citations and owner isolation before reopening access.

## Agent token accounting

[Migration 010](../../services/ai_agent/storage/migrations/010_agent_token_usage.sql) adds `ai_agent_token_usage`. The [meter](../../services/ai_agent/storage/meter.py) isolates measurements by request and graph node. It records one usage ID per observed BMF call or MiniLM batch with owner, request, role, node or operation, model, counts, time, duration, outcome and available workflow, event, attempt, document and revision references. The workflow supplies session and message links. The table contains no prompt or reply text.

| Source | Interpretation |
| --- | --- |
| provider | One application-level BMF invocation. Missing metadata leaves counts null. |
| local | One MiniLM batch measured from its attention mask. |
| step | Graph execution with no BMF call. Its zero marker preserves execution counts. |
| historical | Existing graph event aggregate or retained document revision at migration. The original per-call breakdown is unavailable. Document time uses the last saved update. |

The report sums only this table. It never adds message totals to event or invocation totals. Migration counts a reused positive workflow aggregate once. Replaying a saved answer makes no model call. A genuine retry records a new invocation. Unknown counts remain null. Measurements are written on step or request exit, so a process crash before persistence can leave gaps. Workflow and document foreign keys cascade on deletion.

## Agent configuration versions

[Migration 012](../../services/ai_agent/storage/migrations/012_agent_versions.sql) adds `ai_agent_versions`. Creating a session atomically inserts or reuses a snapshot keyed by agent ID and SHA-256 configuration digest. The composite foreign key on `ai_sessions(agent_id, configuration_version)` binds that chat to the snapshot. Preexisting rows keep their original `agent_version` and a null `configuration_version`. No historical configuration is inferred.

The server configuration controls new assignments and authorization. Snapshots record the profile, system module versions and assigned skills at creation. They persist independently of session deletion. Data Explorer exposes version, agent ID and creation time, with ordinary accounts limited to versions referenced by their sessions. Configuration JSON, including subject lists and document IDs, stays out of the explorer projection.

[Migration 013](../../services/ai_agent/storage/migrations/013_agent_management.sql) adds `ai_user_agents`. Each managed ID points to the selected immutable configuration snapshot and records enabled status, an edit revision, last editor and update time. Editing checks the expected revision under a per-agent transaction lock. Disabled profiles remain stored. Data Explorer limits this table to administrator metadata and excludes profile contents and editor IDs.

## Agent monitoring and scheduling

[Migration 014](../../services/ai_agent/storage/migrations/014_agent_monitoring.sql) indexes role-level token reports and project session history. [Migration 015](../../services/ai_agent/storage/migrations/015_scheduled_specialists.sql) adds the optional workflow due time and a partial index for scheduled work. Neither migration rewrites stored conversations, copies token measurements or changes LangGraph checkpoint identities. Synchronous workflows keep a null due time. Read [scheduled execution](WORKFLOWS.md#scheduled-specialist-turns) before enabling it.

## Playground sessions

[Migration 016](../../services/ai_agent/storage/migrations/016_agent_playground.sql) adds the non-null `ai_sessions.playground` flag. Existing rows default to false. A single transaction pins the configuration, marks the test session and records its first prompt and workflow. The active profile pointer stays unchanged. Normal chat lists and per-agent usage queries exclude flagged sessions. Global monitoring keeps the underlying workflow and token ledger entries. Only the creating request may execute the draft. Stored snapshots grant no permissions.

## Managed configuration history

[Migration 017](../../services/ai_agent/storage/migrations/017_agent_revisions.sql) adds `ai_agent_revisions` with a primary key on agent ID and revision. Each managed save writes the active pointer and its history entry in the same transaction under the profile lock. A revision records the enabled flag, snapshot reference, operation, editor and time. A restore adds a new entry referencing the source revision of the same agent. Several revisions can share a snapshot, including changes to enabled state alone.

Migration imports the current saved revision of each existing database profile with its recorded author and timestamp. Older session and Playground snapshots cannot establish a publication date or enabled state. They remain outside the revision history. An original built-in profile captured at its first edit has no attributed editor or publication time. Data Explorer exposes revision metadata only to its administrators.

## Git source reviews

[Migration 018](../../services/ai_agent/storage/migrations/018_git_source_reviews.sql) stores a single review per User Agent, document and revision in `ai_git_source_reviews`. The server records the reviewer principal and timestamp alongside the topic and source steward. The latest review remains visible after reindexing, marked stale when its revision differs from the active one. Deleting a document cascades its reviews. Assignments and current document permissions govern access. No additional embeddings or usage records are created by review.

## Git repository policies

[Migration 019](../../services/ai_agent/storage/migrations/019_git_repositories.sql) adds unique project/provider/locator connections, per-subject read grants and append-only policy snapshots. The project key is the User Agent ID. Each save replaces the assignments and increments the revision atomically. PostgreSQL stores credential aliases only. The deployment allowlist remains authoritative.

[Migration 020](../../services/ai_agent/storage/migrations/020_git_history.sql) records observed branch and tag heads by repository and full ref, and sanitized commit metadata by repository and SHA. Unknown protection is null. History reads use live Git data. Repeated reads upsert observations. Policy edits clear both derived tables for that repository. Raw file contents, private URLs and author email addresses are excluded from these observations.

## Git source snapshots

[Migration 021](../../services/ai_agent/storage/migrations/021_git_index.sql) adds `ai_git_index_jobs` for project, repository, policy revision, ref, SHA, parser and embedding versions, actor, request, progress and lifecycle. A job UUID is the generation key. At most one ready and one running generation exist per repository/ref. The existing token ledger references the job through nullable `git_job_id`. Status totals aggregate measured MiniLM calls, including failed attempts when embedding completed before a vector failure.

`ai_git_files` records eligible paths, content hashes, sizes, languages, imports and parser modes. `ai_git_symbols` stores qualified definitions and line ranges. `ai_git_chunks` stores canonical text, ordinal, line range and vector ID. The dedicated ChromaDB collection `bmf_git_source_code` holds vectors with the job UUID as `revision_key`. Only current authorized ready jobs can supply evidence. Policy replacement and successful publication retire superseded generations and delete their files, symbols and chunks transactionally. Vector cleanup runs on indexing and retries failed deletes on the next run for that repository.

### Git source synchronization

[Migration 022](../../services/ai_agent/storage/migrations/022_git_sync.sql) adds opt-in `ai_git_sync_schedules` per repository and ref with actor, project, revision, interval, consecutive failures and next due time. `ai_git_sync_jobs` records the trigger, actor, attempt, previous and target SHAs, lease deadline, cancellation, verified chunk cursor, timestamps, sanitized error and index job. A partial unique index permits one running sync per repository and ref. The linked index job retains measured usage. Copied vectors incur no new embedding calls. Schedules are removed on policy replacement. Old attempt records stay scoped to their original revision.

### Approved Git lessons

[Migration 023](../../services/ai_agent/storage/migrations/023_git_lessons.sql) links nominations to Git source reviews and canonical chunk ordinals. It stores a digest, author, audience, version, predecessor, decision and deterministic checks. Decision events retain actor, reason and time. Source deletion cascades. No private chat transcript, copied lesson text, new vector or duplicate token record is stored.

### Git evaluations

[Migration 024](../../services/ai_agent/storage/migrations/024_git_evaluation.sql) stores owner, project, configuration version, suite and first comparable baseline per run. Cases store frozen inputs, expectations, observations, checks and elapsed milliseconds. Successful lesson safety checks trigger a run before publication. The lesson references its evaluation. Playground metadata links the real workflow to the authorized repository policy, skill, configuration, ref and SHA. Workflow deletion removes that link.

### Git monitoring

The [monitor](../../services/ai_agent/git/monitor.py) reads the existing workflow events, token ledger, evaluations and current repository revisions. Git attempt output in `ai_workflow_events.agent_io` carries provider measurements. The overview counts terminal Chat workflows once, using the last Git outcome and review. Playground runs and standalone indexing usage remain separate. Data Explorer matches up to 20 authorized PostgreSQL chunk identifiers per repository to Chroma metadata using the index job UUID as the revision key. No separate monitoring table is required.

## Managed Git approvals

[Migration 025](../../services/ai_agent/storage/migrations/025_git_actions.sql) adds an empty repository writes array. Existing read grants do not authorize changes. ai_git_actions binds a principal, configuration, repository, payload, state, deadline and decision. A partial unique index serializes unresolved dispatches. ai_git_action_events retains decision outcomes without patches. ai_git_staging points to one immutable tree per repository, owner and branch. ai_git_requests and ai_git_comments reference their authorizing actions. Retain audit rows during rollback. No token or chat migration is required.

[Migration 026](../../services/ai_agent/storage/migrations/026_git_approval_mode.sql) allows an explicit approval mode on a per-subject repository assignment. Upgrades retain read mode. Save the policy again to opt in eligible deployment writers. Every decision also rechecks live grants. Reverting application code requires disabling writes and draining outstanding decisions first.

[Migration 030](../../services/ai_agent/storage/migrations/030_web_lessons.sql) stores [verified React/Node.js lessons](react-node-agent/PROJECT_MEMORY.md) and review events. A partial unique index permits one publication per repository, ref and path. A run can supply only one candidate.

[Migration 031](../../services/ai_agent/storage/migrations/031_web_observations.sql) adds ai_web_operations for owner-scoped request correlation and ai_worker_polls for the latest scheduler observation per skill. [Monitoring](react-node-agent/MONITORING.md) uses the existing metering ledger directly. Operation references can outlive an expired job. Deleting the linked workflow or repository cascades to its operations.

[Private staging](react-node-agent/REVIEW_AND_VERIFICATION.md#private-staging) reuses ai_git_actions and ai_git_action_events with web_patch_stage and the verification run UUID. Git stores the private tree. The approval snapshot retains digests and object IDs without copying the source or suite.

[React/Node.js component evaluation](react-node-agent/RELEASE.md) reuses migration 024. ai_git_evaluation_runs separates owner, project, configuration, suite, key and baseline. ai_git_evaluations stores fixed inputs, expected and observed trials, checks and durations. Git and React/Node.js reports filter by suite. Live grades stay outside PostgreSQL.
