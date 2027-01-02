# Phase 07 · URL Content Acquisition

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Execution rules](../MASTER_PROMPT.md)

## Objective

Preview and confirm one saved public URL and support manual refresh.

## Scope

One approved page with existing processing. Preserve behavior outside this phase.

## Prerequisites

Verify [Phase 06](06-security-and-access-control.md) and earlier evidence. Security gate passed and fixture public root configured.

## Existing functionality to reuse

Existing preview, stage, confirm and download functions. Check the [inventory](../AUDIT.md) against the current revision.

## Relevant files and modules

[storage/research_urls.py](../../../../services/ai_agent/storage/research_urls.py), [rag/url_fetch.py](../../../../services/ai_agent/rag/url_fetch.py), [routes.py](../../../../services/ai_agent/routes.py), [web/src/research-collections.tsx](../../../../web/src/research-collections.tsx)

Also inspect [storage/documents.py](../../../../services/ai_agent/storage/documents.py), [storage/research_sync.py](../../../../services/ai_agent/storage/research_sync.py), [rag/retrieve.py](../../../../services/ai_agent/rag/retrieve.py).

## Detailed implementation steps

1. Resolve the saved revision and preview via the existing worker.
2. Bind the owner slot to the source and show the proposed action.
3. Recheck expiry, digest, scope and revision on confirmation and invoke existing import.
4. Enforce managed purpose inside shared confirmation before indexing. Bind one slot to the exact owner, source and configuration. Before publishing, guard direct document reads, prevent unauthorized legacy sync replacement or deletion and refuse collisions with unmanaged documents.

## Backend requirements

Implement preview, import and refresh with no child traversal.

## Frontend requirements

Show excerpt, expiry, pending replacement and clear re-preview guidance.

## Database requirements

Bind preview to configuration and record returned document and revision on success.

## Security requirements

Reject replay, policy withdrawal and different-origin duplicate reuse. Phase 15 adds conflict history. Apply the [security controls](../SECURITY.md).

## Automated tests

Simulate timeout, oversize, changed bytes, superseded preview and stale revision. Exercise confirmed fixture import.

## Manual verification

Preview A, then B, confirm that A is superseded and import B. Refresh unchanged B.

## Acceptance criteria

Only confirmed current content is imported and no linked page is fetched.

Test legacy-to-managed and managed-to-legacy token rejection, edit during fetch, archive, policy withdrawal, failed page binding and a due legacy sync cycle. Require zero exposed unbound results.

## Regression checks

Run URL and storage and existing Research preview browser journey. Use the [evaluation matrix](../EVALUATION.md).

## Definition of done

Fixture checks, manual verification and regressions pass. Record the acceptance result and evidence before advancing. Stop on any missing required check.

## Required verification evidence

Preview decisions, request counts and document IDs. Include revision, commands, environment, evidence level, outcomes, skips and cleanup in the register.

## Dependencies on subsequent phases

[Phase 08 · Content Extraction and Cleaning](08-content-extraction-and-cleaning.md) depends on this result. Hand off preview decisions, request counts and document IDs.
