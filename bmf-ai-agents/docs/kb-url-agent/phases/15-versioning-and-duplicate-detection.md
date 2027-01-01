# Phase 15 · Versioning and Duplicate Detection

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Execution rules](../MASTER_PROMPT.md)

## Objective

Handle repeated, changed and identical cross-origin content without losing provenance.

## Scope

Page identity, revision history and retirement. Preserve behavior outside this phase.

## Prerequisites

Verify [Phase 14](14-authentication-and-enterprise-sources.md) and earlier evidence. Provider boundaries and page identities are stable.

## Existing functionality to reuse

Digest matching, expected revisions, retirement and collection pins. Check the [inventory](../AUDIT.md) against the current revision.

## Relevant files and modules

[storage/research_urls.py](../../../../services/ai_agent/storage/research_urls.py), [storage/documents.py](../../../../services/ai_agent/storage/documents.py), [storage/research.py](../../../../services/ai_agent/storage/research.py), [reconcile_documents.py](../../../../services/ai_agent/reconcile_documents.py)

Also inspect [storage/migrations/002_documents.sql](../../../../services/ai_agent/storage/migrations/002_documents.sql).

## Detailed implementation steps

1. Classify unchanged, changed, conflicting and withdrawn content.
2. Keep each origin independent and preserve the existing document on a duplicate conflict.
3. Recheck digest and expected revision under lock, then publish history and require explicit repinning.
4. Use existing owner/hash uniqueness. Record a different-origin duplicate as a non-published conflict with its own page metadata. A later distinct version may index independently. Do not introduce alternate citation aliases without end-to-end page identity.

## Backend requirements

Resolve citations from authorized page evidence. Reject ambiguous reuse and protect the original when a second source diverges.

## Frontend requirements

Explain reuse, revisions, pending repin and retained personal copies.

## Database requirements

Append revision metadata and reconcile orphan vectors. Keep histories scoped and avoid promising retired bytes.

## Security requirements

Revoke links independently. Never infer shared access from matching content hashes. Apply the [security controls](../SECURITY.md).

## Automated tests

Race refreshes, diverge two equal pages, withdraw one, fail a replacement and retry.

## Manual verification

Compare history after unchanged and changed reads, inspect the conflict and later distinct citations and renew a stale pin.

## Acceptance criteria

Unchanged content creates no revision. A real change creates one revision and old pins cannot silently follow it.

Demonstrate no wrong-origin citation, no unintended overwrite and no change to the first source when a conflicting source is removed.

## Regression checks

Run URL and storage, Providers and Collection access with legacy duplicates. Use the [evaluation matrix](../EVALUATION.md).

## Definition of done

Fixture checks, manual verification and regressions pass. Record the acceptance result and evidence before advancing. Stop on any missing required check.

## Required verification evidence

Digest decision table, revision counts and duplicate withdrawal results. Include revision, commands, environment, evidence level, outcomes, skips and cleanup in the register.

## Dependencies on subsequent phases

[Phase 16 · Automatic Synchronization](16-automatic-synchronization.md) depends on this result. Hand off digest decision table, revision counts and duplicate withdrawal results.
