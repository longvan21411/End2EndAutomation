# Storage design

## Authority and ownership

PostgreSQL owns authorization, versions and operation state. Chroma supplies rebuildable candidates. Original files remain under the existing managed storage lifecycle. Use the existing [migration runner](../../../services/ai_agent/storage/database.py), [chat storage](../../../services/ai_agent/storage/chat.py), [checkpoints](../WORKFLOWS.md) and [platform data model](../DATA_MODEL.md).

| Existing records | Authority to preserve |
|---|---|
| `ai_user_agents`, `ai_agent_versions`, `ai_agent_revisions`, `ai_sessions` | Effective profile, history and session binding. Environment configuration can override a saved entry. |
| `ai_documents`, indexed chunks and assigned repository records | Source owner, visibility, current revision and locator. A vector match conveys no read grant. |
| Git connections, scoped files and indexes | Assigned repository, allowed ref and path, exact commit and index freshness |
| `ai_req_profiles`, `ai_req_versions`, `ai_req_records` and membership | Requirement policy, private revisions, approved packet and baseline pins. Do not copy receipts into another project. |
| `ai_workflows`, `ai_workflow_events`, `ai_agent_jobs`, `ai_agent_token_usage` | Owning workflow, approved jobs, execution history and original provider measurements |

## Proposed additions

Prove the existing service cannot carry the semantics before creating a table. Names are logical proposals. Choose migration numbers at implementation time after checking the then-current sequence. The audited tree ends at [048](../../../services/ai_agent/storage/migrations/048_requirement_records.sql).

| Phase | Proposed family and keys | Lifecycle and integrity |
|---|---|---|
| 02 | `project_policy` keyed by project and revision, unique active head | Immutable digest, enabled capabilities, source classes, limits, reviewer policy, actor and time. No secrets. Match User Agent configuration separately. |
| 03–05 | `project_sources`, `project_terms`, `project_components` keyed by project, visibility scope, stable ID and revision | Include owner or explicit shared ACL, source version, approval state, validity window, aliases or typed relations. Unique active normalized term per namespace. |
| 06–14 | `evidence_refs` only when a native reference is insufficient | Project, owner, kind, native ID, revision, locator, digest, collected time, expiry, configuration, optional build. Unique typed pin. Re-resolve against source, never authorize by possession. |
| 15 | `project_edges` and edge decisions | Two scoped pins, relation, revision, proposal, reviewer and decision. Unique current confirmed tuple. Index forward and reverse. Keep native Requirement links authoritative. |
| 16 | `project_lessons` or a compatible existing project lesson record | Revision, source pins, audience, review, effective and expiry times, replacement and withdrawal. No automatic reuse of chat text. |
| 17 | `project_plans`, `project_tasks`, task attempts and usage references | Parent workflow, scope, plan hash, operation key, dependency IDs, lease generation, expiry, budget, status, result pins. Unique parent plus task key and attempt. Reference ledger IDs uniquely. |
| 18–20 | Derived views, evaluation manifest and decision evidence | Prefer recomputation. Retain only sanitized fixture identifiers, versions, counts, timings, approvals and report definitions. No duplicate usage table. |

Use composite scope constraints for foreign keys. For polymorphic references use a typed resolver and transactional validation. Enforce an explicit sharing decision before crossing owners. Include actor, scope and project in every index and query where relevant. Do not make a model responsible for tenant filtering.

## Writes and recovery

1. Lock the affected scope or compare expected versions. Compute a canonical operation digest. An identical authorized retry returns the recorded receipt, a changed request under that key conflicts.
2. Stage large files and vectors out of view. Publish a new active pointer atomically after validation. On failure retain the previous active version and reconcile staging. Never hold a database transaction while waiting for external I/O.
3. Withdrawal immediately hides the revision and its derivatives. Invalidate caches, summaries, exports and graph counts. Reconcile delayed vector deletion and file cleanup using [existing reconciliation](../../../services/ai_agent/reconcile_documents.py). Preserve required audit history under the owning retention policy.
4. Use additive, backward-readable changes and a default-disabled rollout. Test old and new readers, populated upgrades, interrupted writes, duplicate requests and rollback with preserved counts. Restore from a coordinated backup for destructive failures. Do not drop shared data during feature rollback.
