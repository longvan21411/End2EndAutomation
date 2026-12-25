# AI Agent data model

Proposed persistence contracts for the [API](API_DESIGN.md). PostgreSQL determines ownership, visibility and workflow state. Original files support rebuilding the knowledge index. ChromaDB is a derived search index.

## PostgreSQL

The [Phase 07 migration](../../services/ai_agent/storage/migrations/004_workflows.sql) adds ai_workflows, ai_actions and ai_workflow_events. The workflow UUID is the LangGraph thread ID. The session and sequence identify the initiating message. Its adjacent assistant message holds the final reply. One partial unique index limits active work to one turn per session. A temporary draft lets recovery reuse a completed model result. Checkpoints hold bounded routing state and references. Events contain timing and outcomes. [Migration 005](../../services/ai_agent/storage/migrations/005_agent_usage.sql) adds nullable token usage per role execution. LangGraph manages its own tables through PostgresSaver.setup. Session deletion removes those threads and cascades application records in one transaction. See [workflow recovery](WORKFLOWS.md#recovery-and-retention).

The [Phase 06 migration](../../services/ai_agent/storage/migrations/003_memory.sql) adds ai_messages.retrieval and ai_memory_entries. Each entry records approval time, embedding version and a deterministic vector ID scoped by kind, owner and source message. Chroma stores vectors and keys. PostgreSQL holds the text and checks visibility before and after ranking. A pending write has ready=false. A null source message queues vector removal after session deletion or opt-out. See [memory recovery](AGENTIC_RAG.md#deletion-and-recovery).

The [Phase 05 migration](../../services/ai_agent/storage/migrations/002_documents.sql) adds ai_documents, ai_chunks and ai_revision_cleanup. Repository rows have a null owner and require explicit reader permission. Private uploads belong to a principal. Chroma stores vectors keyed by scope, document UUID, revision and ordinal. Each query filters to revision keys selected by PostgreSQL before ranking, then joins returned vector IDs back to active authorized chunks. Original filenames are labels only. Files use generated document UUIDs and revision numbers. The service stores the active SHA-256 digest, splitter settings, embedding version, text and locators in PostgreSQL. The cleanup table tracks staged and superseded revisions until the corresponding files and vectors are removed. See [recovery](RAG.md#limits-recovery-and-verification).

The [Phase 03 migration](../../services/ai_agent/storage/migrations/001_chat.sql) implements ai_principals, ai_sessions and ai_messages. Messages carry JSON usage, citation and tool summary fields. Phase 04 writes sanitized tool summaries in ai_messages.tools_used with the completed reply and derives issues from their statuses. Provider IDs and raw arguments are excluded from the summaries. Chat replay compares the stored session and normalized message directly and uses the adjacent assistant sequence. Keys expire logically after 24 hours and clear on reuse or session deletion. Deletion cascades synchronously while all state is in PostgreSQL. The table below describes the target design for later phases.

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
| workflow_events | workflow_id and sequence, step, agent role, outcome, duration, safe issue, timestamp |
| actions | action_id, workflow_id, operation, immutable argument snapshot, status, decision maker, comment and decision time. Only one transition out of pending |
| tool_calls | call_id, message_id, optional workflow_id and action_id, name, sanitized result, status, duration and unique execution key |
| request_keys | Unique owner, operation and idempotency key, request digest, result reference and expiry. Reauthorize before replay |
| memory_entries | entry_id, owner_id, kind, source message references, eligibility or approval, vector_id and deletion state |
| cleanup_jobs | job_id, owner_id, resource type and ID, storage keys, state and attempts. Survive parent deletion until external cleanup succeeds |

Use the PostgreSQL LangGraph checkpointer’s own versioned tables. Bind each thread to its workflow. Restrict resume and checkpoint deletion to the application. Avoid duplicating raw prompts or tool secrets in events.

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
