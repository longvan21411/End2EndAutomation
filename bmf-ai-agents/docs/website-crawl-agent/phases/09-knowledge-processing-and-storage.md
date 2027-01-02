# Phase 09 · Knowledge Processing and Storage

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Execution rules](../MASTER_PROMPT.md)

## Objective

Make confirmed content searchable and recoverable across restarts.

## Scope

Document persistence and verified publication. Preserve behavior outside this phase.

## Prerequisites

Verify [Phase 08](08-content-extraction-and-cleaning.md) and earlier evidence. Extraction fixtures pass and durable originals, SQL and Chroma are available.

## Existing functionality to reuse

Document indexing, embedding, retirement and reconciliation. Check the [inventory](../AUDIT.md) against the current revision.

## Relevant files and modules

[storage/documents.py](../../../../services/ai_agent/storage/documents.py), [rag/ingest.py](../../../../services/ai_agent/rag/ingest.py), [rag/embeddings.py](../../../../services/ai_agent/rag/embeddings.py), [rag/retrieve.py](../../../../services/ai_agent/rag/retrieve.py), [reconcile_documents.py](../../../../services/ai_agent/reconcile_documents.py)

Also inspect [storage/database.py](../../../../services/ai_agent/storage/database.py), [storage/chat.py](../../../../services/ai_agent/storage/chat.py).

## Detailed implementation steps

1. Pass confirmed bytes through the existing pipeline once.
2. Associate only a verified ready revision with each page.
3. Interrupt writes at each store boundary and reconcile before retry.
4. Reconcile after failure between document activation and managed-page binding. Compare ai_chunks ordinals and locators with Chroma IDs. Preserve the older authorized revision or hide the page when recovery is incomplete.

## Backend requirements

Return ready only after matching metadata and vectors. Preserve duplicate decisions.

## Frontend requirements

Show document status, chunk count and recovery guidance.

## Database requirements

Compare SQL revision and digest, original checksum and Chroma IDs before and after restart.

## Security requirements

Filter by owner and exclude incomplete revisions even during recovery. Apply the [security controls](../SECURITY.md).

## Automated tests

Exercise repeated import, vector failure, original loss, reconciliation and restart retrieval.

## Manual verification

Import a known phrase, restart all three stores and retrieve it with publisher access disabled.

## Acceptance criteria

No partial results leak and the same eligible revision and citation survive restart.

Inject a failure at each persistence boundary and verify idempotent recovery with no orphaned visible results. Confirm public and private uploads still work independently.

## Regression checks

Run URL and storage and Shared RAG including upload and reindex checks. Use the [evaluation matrix](../EVALUATION.md).

## Definition of done

Fixture checks, manual verification and regressions pass. Record the acceptance result and evidence before advancing. Stop on any missing required check.

## Required verification evidence

Before and after manifest, recovery outcomes and retrieval hit. Include revision, commands, environment, evidence level, outcomes, skips and cleanup in the register.

## Dependencies on subsequent phases

[Phase 10 · Import Execution and Monitoring](10-import-execution-and-monitoring.md) depends on this result. Hand off before and after manifest, recovery outcomes and retrieval hit.
