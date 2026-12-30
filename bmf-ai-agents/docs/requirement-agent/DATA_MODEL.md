# Proposed PostgreSQL data model

These are logical tables for phase planning. No migration numbers are reserved. Confirm reuse against [existing storage](../DATA_MODEL.md) and [migrations](../../../services/ai_agent/storage/migrations) before adding tables. Keep existing identities, assigned document revisions, job infrastructure, workflow history and `ai_agent_token_usage` authoritative.

## Entities

Each proposed row has a stable UUID, project and User Agent scope, creator and creation time. Resolve allowed accounts through current grants. Keep personal inputs owner-scoped. Versioned families use an identity plus immutable revision number. Include scope in foreign keys and uniqueness constraints.

| Phase | Entity | Principal fields and invariants |
|---|---|---|
| 04 | ai_req_profiles | Profile ID, version, glossary, rules, stakeholder roles, guidance references, digest. Unique profile/version. |
| 05 | ai_req_sources | Assigned document ID and revision, content digest, parser version, status and locator manifest. Unique import per revision and parser configuration. |
| 06 | ai_req_requirements | Unique project key, stable ID, current version pointer, lifecycle and lock version. Pointer must belong to this identity. |
| 06 | ai_req_versions | Requirement ID, revision, parent, wording, normalized fields, origin, assumptions, profile version and digest. Unique identity/revision. |
| 06 | ai_req_spans | Version, source revision, locator and excerpt digest. Multiple ordered spans per version. |
| 07 | ai_req_categories | Version, axis, label, method, rule version and reviewer override. Unique tag per axis and version. |
| 08 | ai_req_findings | Target version, rule version, fingerprint, location, severity, state and disposition. Unique active fingerprint per target. |
| 09 | ai_req_relationships | From/to requirement versions, relation, rationale and confirmation. Canonical order for symmetric edges. |
| 10 | ai_req_decisions | Finding or question, affected version, answer, actor, rationale and superseded decision. Append only. |
| 11 | ai_req_reviews | Target kind, exact version or member digest, actor, role, outcome, reason and timestamp. Prevent repeated decisions on retry. |
| 11 | ai_req_baselines | Baseline key, profile version, member digest, approval and predecessor. Unique name and revision within scope. |
| 11 | ai_req_baseline_members | Baseline, requirement and exact version. One version per requirement per baseline. |
| 12 | ai_req_work_items | Kind, stable key, revision, parent version, story or structured criterion, review state. Validate hierarchy. |
| 12 | ai_req_work_item_sources | Work item version and requirement version. Unique pair, many-to-many. |
| 13 | ai_req_traceability | Requirement version, link type, artifact kind, ID, revision, evidence digest and confirming review. Unique typed edge. |
| 14 | ai_req_change_requests | Base manifest, proposed revisions, field diff, impact snapshot, status and review reference. |
| 15 | ai_req_test_cases | Case key and version, criterion version, preconditions, steps, oracle, cleanup and review status. |
| 16 | ai_req_evidence | Case or requirement version, build or commit, run reference, observation digest, verdict and expiry. Separate execution from assessment. |
| 18 | ai_req_reports | Filter digest, baseline, source manifest, metric version, generated time, protected artifact reference and expiry. |

## Integrity and operations

- Index scoped project keys, source revision and locator, open findings by severity, relationship endpoints in both directions, baseline membership, job status and expiry. Verify query plans with populated fixtures.
- Enforce local references with composite foreign keys or typed join tables. Resolve external artifact references through the owning service on write and every read. Never treat an opaque ID or historical grant as authorization.
- In a transaction compare the expected head, insert the revision, update the head and record the audit event. Serialize competing baseline confirmations over a frozen manifest. Deduplicate retries by scoped actor, operation, key and input digest.
- On withdrawal block reads immediately, invalidate derived indexes and reports and reconcile deletion with retry. Retain only permitted audit metadata. Mark dependent versions unavailable when evidence must be removed. Do not silently substitute new content into history.
- Follow [storage conventions](../STORAGE.md). Test fresh install, repeat migration, populated upgrade, failed publication, concurrent writes, restoration and rollback on disposable copies. Compare existing rows, references, grants and ledger totals before and after. Document any forward-only recovery before rollout.

## Phase 03 storage

[Migration 042](../../../services/ai_agent/storage/migrations/042_requirement_guidance.sql) adds a nullable `requirement` JSON object to `ai_official_sources`. Existing rows remain null. The constraint restricts populated values to Requirement publications without a design policy. The document UUID and revision key bind the policy to the edition, source URL, title, rights, digests, approving account, review timestamp and optional retirement timestamp. The policy records project, steward, class, permitted use, approval and disabled model transfer.

[Document storage](../../../services/ai_agent/storage/documents.py) uses a project and title digest in the owner's reserved publication path. The existing active revision pointer publishes indexed chunks and metadata together. [Retrieval](../../../services/ai_agent/rag/requirements.py) checks assignment, ownership, project, review state, index version and revision before and after vector lookup. The service stores no summary cache or additional usage ledger.

For rollback, disable the grants before rolling back application code. Retain the nullable column and publication data for recovery. Removing populated metadata would lose the access policy. The disposable upgrade test uses a transaction rollback to verify that existing publication rows survive the schema change.

## Phase 04 storage

[Migration 043](../../../services/ai_agent/storage/migrations/043_requirement_profiles.sql) creates two tables. Existing sessions, usage rows and User Agent configuration hashes remain unchanged.

- `ai_req_profiles` stores the stable profile UUID and one row per project revision with normalized JSON policy, SHA-256 digest, actor, timestamp and actor-scoped operation key. The highest committed revision is active. [Profile writes](../../../services/ai_agent/agents/requirement_profile.py) serialize changes with advisory locks, compare the expected revision and append the new decision in a transaction. The row records the edit. Historical policies are read through current authorization.
- `ai_req_session_profiles` binds each new profiled Requirement session to a project and revision through a composite foreign key. Deleting the session removes the binding. The existing workflow stores the project, revision and matched term names in retrieval metadata. Delivery resolves those names from the original policy after checking current access. No model prompts or additional token records are stored in these tables.

Recover an earlier policy by validating its references and saving its contents as a new revision against the current head. Preserve the two tables for history. The disposable migration check exercises rollback in a populated session schema. Older application code cannot enforce the new policy, so suspend affected grants before any application rollback.

## Phase 05 storage

[Migration 044](../../../services/ai_agent/storage/migrations/044_requirement_sources.sql) adds owner- and project-scoped source storage. The [publisher](../../../services/ai_agent/storage/requirement_sources.py) reuses the original-file location and existing writer lock mechanism. Private source uploads remain separate from model-visible knowledge. One project and account can hold different revisions of the same filename without affecting another project.

- `ai_req_sources` records the stable source UUID, revision, filename, optional profile revision, content digest, parser version, coverage and gaps. The highest committed revision is current.
- `ai_req_source_blocks` preserves immutable locations, wording, status and span digests under a composite source foreign key. UUIDs support cursors and ordinals preserve source order.
- `ai_req_imports` binds an actor and project operation key to an input digest and the published revision. Reusing a key with a different payload fails.
- `ai_req_file_cleanup` reserves a cleanup task before writing an original. Publication commits the manifest, blocks and retry binding while removing the task in the same transaction. A failed transaction leaves cleanup eligible for retry. Withdrawal deletes the scoped rows and queues the originals atomically. [Reconciliation](../../../services/ai_agent/reconcile_documents.py) uses the same writer lock as publication.

Back up the originals directory and database together. The upgrade is additive. Suspend source writes before rolling back application code and retain these tables and originals for recovery. A populated schema rollback is exercised in the disposable integration suite.

## Phase 06 storage

[Migration 045](../../../services/ai_agent/storage/migrations/045_requirement_extraction.sql) extends the Phase 05 block key with an extractor version in `ai_req_extraction_blocks`. Every processed block has one outcome, including blocks without obligations. The [draft service](../../../services/ai_agent/storage/requirement_drafts.py) commits coverage, identities, spans, versions and the operation receipt together under the source lock.

- `ai_req_requirements` has a stable UUID and a unique project key. A digest of the ordered spans is unique within the pinned owner, project, source revision, block and extractor. Source and profile versions follow the block reference. Extracted fields and review flags describe the original source across all wording revisions.
- `ai_req_versions` stores immutable wording, digest, creator, time, origin and preceding revision. Deferred foreign keys keep the current pointer and parent within the same identity. `ai_req_spans` stores ordered source offsets, roles and digests shared by these revisions.
- `ai_req_draft_operations` stores scoped input digests and receipts for retries. Source withdrawal cascades through receipts, coverage and history. Project prefix counters in `ai_req_key_counters` survive withdrawal to avoid reissuing keys. The default format is `REQ-######`. An exhausted profile format returns a conflict.

Run the [disposable integration checks](../../../tests/test_requirement_extraction.py) through `bash scripts/check-ai-rag.sh`. The migration rehearsal copies populated source tables into a temporary schema and rolls back the upgrade. Disable the grant before reverting application code. Retain populated tables and backups for recovery.

## Phase 07 storage

[Migration 046](../../../services/ai_agent/storage/migrations/046_requirement_classification.sql) adds `ai_req_categories` (composite key `(requirement_id, revision, axis, label)` for independent multi-tag `level` and `attribute` labels with `rule`/`manual` provenance), `ai_req_normalizations` (normalized constraints, flags, rationale and override provenance per requirement revision), and `ai_req_classification_operations` (scoped idempotent receipts). Manual overrides on a revision are preserved when automated classification or normalization is rerun on that same revision.

## Phase 08 storage

[Migration 047](../../../services/ai_agent/storage/migrations/047_requirement_quality.sql) adds `ai_req_findings` with a unique fingerprint per draft revision. The [quality service](../../../services/ai_agent/storage/requirement_quality.py) commits findings and scoped `ai_req_quality_operations` receipts together. Receipts retain the original request ID, evidence references and decisions across retries. Changed peer evidence reopens a matching dismissed finding. The previous dismissal remains historical. A new target revision has its own findings.

The `ai_req_quality_peers` and `ai_req_current_findings` views exclude superseded sources from candidate selection and hide stale duplicate matches. Withdrawal cascades from the target draft into findings and receipts. Disable quality grants before reverting the application and preserve populated tables for recovery. Run `bash scripts/check-ai-rag.sh` for the [populated rollback and API fixtures](../../../tests/test_requirement_quality.py).

## Phase 09 storage

[Migration 048](../../../services/ai_agent/storage/migrations/048_requirement_records.sql) stores immutable scoped JSON receipts in `ai_req_records` and pins each version in `ai_req_record_members`. The [record service](../../../services/ai_agent/storage/requirement_records.py) locks the source scope, checks current grants before work and publication, and binds retry keys to actor, project and input digest. Typed edges are part of a bounded report. They reference only authorized members. Deleting any version removes all dependent records in the same transaction. Disable the grants to roll back application access and keep the populated tables and invalidation trigger intact. Rehearse upgrades using the [disposable fixtures](../../../tests/test_requirement_conflicts.py).

## Phase 10 storage

[Clarifications and answers](../../../services/ai_agent/agents/requirement_clarifications.py) reuse the [Phase 09 records](#phase-09-storage). The question UUID and expected head link append-only answers to their original evidence. The source lock serializes decisions. Acceptance, the new target version, rerun findings, checks and receipt commit together. Historical answers reference the resulting draft. Withdrawal invalidates the thread and its decisions.

## Phase 11 storage

[Specification content](../../../services/ai_agent/agents/requirement_specifications.py), independent reviews and baselines use the [record store](#phase-09-storage). The digest covers the sorted evidence, revision IDs, profile digest, proposed scope and goal, named reviewer, open questions and analysis. Separate operation records may have different request IDs but identical content digests. A review stores the actual actor and the author's scope. Under the source lock, approval and freeze reconstruct the packet, verify currency and compare digests. Freeze saves a complete snapshot and member references in one transaction. The application exposes no baseline update action.

## Phase 12 storage

[Story and criterion proposals](../../../services/ai_agent/agents/requirement_stories.py) share an immutable revision in the [record store](#phase-09-storage). Stable story, feature, epic and criterion IDs are scoped to the story lineage. The record UUID selects an exact version. Each criterion pins one member and uses its wording as the expected result. Readiness is a separate attributed record over the story digest. Reads check member currency and supersession under the source lock. Replayed receipts preserve the original response. Use GET for current status.

## Phase 13 storage

[Traceability](TRACEABILITY.md#phase-13-operating-guide) uses the existing [immutable records](#phase-09-storage) with kind `links`. Each receipt stores the confirmer, rationale, source pin and target reference. Requirement pairs pin both members. External evidence stays in the operator inventory. Views resolve grants and applicability again before delivery. Source withdrawal cascades through the member references.

## Phase 14 storage

[Change requests](CHANGE_MANAGEMENT.md#phase-14-operating-guide) store the base digest, proposal, field differences, limited impact graph and affected revisions in `changes` records. Both retained and removed members have version references. A separate `change-decisions` receipt records the actor and decision. The source lock serializes competing changes. A fresh digest check, draft writes and decision publication share one transaction.

## Phase 15 storage

[Case plans](TRACEABILITY.md#phase-15-test-plans) and reviews use `cases` and `case-reviews` records. Stable case keys depend on the full proposed case, parent criterion and story revision. Review checks the plan digest under the source lock and records the reviewer. Traceability resolves current story state before counting those cases. Run matching requires both the reviewed case key and digest.

## Phase 16 storage

[Implementation assessments](TRACEABILITY.md#phase-16-implementation-compliance) are computed on demand. The server records the build, baseline ID, report digest, reviewer, decision, rationale and pinned members in `verification` records. It rechecks the digest on publication and replay. External evidence stays under its owning service or operator inventory. No release state is written.

## Phase 17 views and exports

[Workspace search and exports](../../../services/ai_agent/agents/requirement_workspace.py) read existing project records and current pins. There is no persisted search, draft cache or download URL. POST search filters and page numbers in the request body. Record metadata returns ten results per page. Only the named reviewer has cross-account access to the assigned packet and its review. Selected snapshots are rendered in memory, reauthorized before delivery and marked private and non-cacheable. Spreadsheet cells use inline text. The [operating guide](WORKSPACE.md) covers reviewer setup and recovery.

### Phases 18 and 19

Reports are transient reads of the authorized workspace and usage ledger. [Handoffs](INTEGRATIONS.md#phase-19-operation) use the existing private records and version membership tables. The operation digest covers the selected pin, approved tasks and deadline. Each receipt holds a parent ID, child references, configuration and profile identity, citations, outcomes and references to original usage. Withdrawing the source cascades through the existing invalidation trigger. Neither phase requires a schema change.
