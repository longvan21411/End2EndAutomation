# Phase 03 · Database and Data Model

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Execution rules](../MASTER_PROMPT.md)

## Objective

Persist independent owner-scoped sources before enabling fetches.

## Scope

Storage and migration lifecycle only. Preserve behavior outside this phase.

## Prerequisites

Verify [Phase 02](02-system-agent-registration.md) and earlier evidence. Confirm the migration head and agree deletion semantics.

## Existing functionality to reuse

Principal and document keys and migration runner. Check the [inventory](../AUDIT.md) against the current revision.

## Relevant files and modules

[migrate.py](../../../../services/ai_agent/migrate.py), [storage/database.py](../../../../services/ai_agent/storage/database.py), [storage/documents.py](../../../../services/ai_agent/storage/documents.py), [storage/migrations](../../../../services/ai_agent/storage/migrations)

Also inspect [storage/migrations/002_documents.sql](../../../../services/ai_agent/storage/migrations/002_documents.sql), [tests/test_research_recovery.py](../../../../tests/test_research_recovery.py).

## Detailed implementation steps

1. Create additive source and page relations per data model.
2. Implement owner-scoped create, list, revision update and archive operations.
3. Rehearse upgrade and recovery on populated fixtures.
4. Exercise the [migration compatibility gates](../DATA_MODEL.md) on a populated 060 snapshot and a fresh store. Check owner/source and active owner/hash constraints and the independent checkpoint setup.

## Backend requirements

Return stable IDs and detect concurrent edits.

## Frontend requirements

Specify saved, archived and conflict display states without exposing unfinished controls.

## Database requirements

Enforce active uniqueness, indexes, positive revisions and safe document references.

## Security requirements

Reject cross-owner document links and client-selected ownership. Apply the [security controls](../SECURITY.md).

## Automated tests

Exercise fresh and populated migration, duplicate active rows, cross-account isolation and restart.

## Manual verification

Save two fixtures, restart storage, edit one and compare the other.

## Acceptance criteria

Both records survive restart and an archive leaves shared document references intact.

Apply migrations twice. Confirm identical legacy counts, grants and references after the second run and a successful matched restore.

## Regression checks

Run URL and storage plus Collection access and inspect prior row counts. Use the [evaluation matrix](../EVALUATION.md).

## Definition of done

Fixture checks, manual verification and regressions pass. Record the acceptance result and evidence before advancing. Stop on any missing required check.

## Required verification evidence

Schema diff, constraints, restart comparison and rollback log. Include revision, commands, environment, evidence level, outcomes, skips and cleanup in the register.

## Dependencies on subsequent phases

[Phase 04 · URL Management API](04-url-management-api.md) depends on this result. Hand off schema diff, constraints, restart comparison and rollback log.
