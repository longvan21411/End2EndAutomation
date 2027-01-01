# Phase 11 · Research Agent Integration

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Execution rules](../MASTER_PROMPT.md)

## Objective

Answer questions from saved knowledge with accurate URL citations.

## Scope

Private Research evidence and answer attribution. Preserve behavior outside this phase.

## Prerequisites

Verify [Phase 10](10-import-execution-and-monitoring.md) and earlier evidence. A ready indexed fixture and existing private Research collection are available.

## Existing functionality to reuse

Research search, evidence candidates and decision pipeline. Check the [inventory](../AUDIT.md) against the current revision.

## Relevant files and modules

[agents/system/research.py](../../../../services/ai_agent/agents/system/research.py), [storage/research.py](../../../../services/ai_agent/storage/research.py), [rag/retrieve.py](../../../../services/ai_agent/rag/retrieve.py), [rag/decision.py](../../../../services/ai_agent/rag/decision.py), [web/src/playground.tsx](../../../../web/src/playground.tsx)

Also inspect [routes.py](../../../../services/ai_agent/routes.py), [storage/documents.py](../../../../services/ai_agent/storage/documents.py).

## Detailed implementation steps

1. Resolve eligible page revisions under Research knowledge.
2. Carry page URL, revision and excerpt reference through ranking.
3. Recheck citations before composing and abstain when evidence is insufficient.
4. Preserve document_id, revision, chunk_id, source and locator from retrieve.search. Revalidate managed source identity and eligibility in retrieve.visible and history. Check direct personal search separately from assigned collection retrieval.

## Backend requirements

Keep retrieval free of publisher calls and enforce the corpus fingerprint.

## Frontend requirements

Show safe source links, revision and evidence gaps.

## Database requirements

Join only current ready documents and permitted page references.

## Security requirements

Treat retrieved instructions as untrusted data and suppress stale or withdrawn evidence. Apply the [security controls](../SECURITY.md).

## Automated tests

Test known answer, unsupported query, wrong project, revoked access and instruction-like passages with publisher transport disabled.

## Manual verification

Ask two fixture questions in Playground, inspect citations and compare with the original text.

## Acceptance criteria

All supported fixture answers cite the correct URL and unsupported questions claim no source.

Assert exact origin and chunk for each rendered citation. Suppress revoked response text as well as citation links and test changed source metadata with unchanged document ID.

## Regression checks

Run Collection access and Shared RAG plus Research synthesis checks. Use the [evaluation matrix](../EVALUATION.md).

## Definition of done

Fixture checks, manual verification and regressions pass. Record the acceptance result and evidence before advancing. Stop on any missing required check.

## Required verification evidence

Query-to-citation table and zero outbound publisher calls. Include revision, commands, environment, evidence level, outcomes, skips and cleanup in the register.

## Dependencies on subsequent phases

[Phase 12 · Knowledge Assignment and Sharing](12-knowledge-assignment-and-sharing.md) depends on this result. Hand off query-to-citation table and zero outbound publisher calls.
