# Phase 16 · Automatic Synchronization

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Execution rules](../MASTER_PROMPT.md)

## Objective

Support manual checks and opt-in refresh without competing writers.

## Scope

Due checks and previously authorized replacements. Preserve behavior outside this phase.

## Prerequisites

Verify [Phase 15](15-versioning-and-duplicate-detection.md) and earlier evidence. Revision rules and an isolated scheduler harness are ready.

## Existing functionality to reuse

Existing due batch, document lock and provider access checks. Check the [inventory](../AUDIT.md) against the current revision.

## Relevant files and modules

[sync_research.py](../../../../services/ai_agent/sync_research.py), [storage/research_sync.py](../../../../services/ai_agent/storage/research_sync.py), [storage/research_urls.py](../../../../services/ai_agent/storage/research_urls.py), [web/src/research-monitor.tsx](../../../../web/src/research-monitor.tsx)

Also inspect [storage/documents.py](../../../../services/ai_agent/storage/documents.py).

## Detailed implementation steps

1. Map source preferences to one effective document schedule.
2. Keep access rechecks independent of replacement opt-in.
3. Coordinate manual jobs and scheduled work, bound retries and surface stale or pending changes.
4. Extend the existing bounded worker. It selects ten due documents, currently retries after ten minutes and normally checks after sixty. Separate access-check deadlines from replacement cadence and coordinate both APIs. Never expand crawl scope during sync.

## Backend requirements

Use the existing external scheduler entry point. Recheck due time, permission and version after claiming. Avoid automatic expansion of crawl scope.

## Frontend requirements

Show last attempt, last success, next check, opt-in and repin status.

## Database requirements

Reuse ai_research_sync and persist settings. Reject conflicting document schedules and handle archival.

## Security requirements

Differentiate withdrawal from transient failure. Stop scheduled reads for disabled sources without weakening access enforcement. Apply the [security controls](../SECURITY.md).

## Automated tests

Advance a fake clock through unchanged, changed, unavailable, revoked and overlapping manual runs. Exercise a real disposable worker batch.

## Manual verification

Set an interval, trigger a due check, inspect status, disable replacement and repeat.

## Acceptance criteria

One effective update occurs per due revision, denied content is inaccessible and disabled replacement leaves bytes unchanged.

With replacement off, verify authorization checks still run. Confirm archived pages stop scheduling, transient failures retain safe state, and confirmed denial never deletes unrelated documents.

## Regression checks

Run URL and storage, Providers and legacy sync tests. Use the [evaluation matrix](../EVALUATION.md).

## Definition of done

Fixture checks, manual verification and regressions pass. Record the acceptance result and evidence before advancing. Stop on any missing required check.

## Required verification evidence

Due-time trace, lock outcomes, withdrawal observation and scheduler prerequisites. Include revision, commands, environment, evidence level, outcomes, skips and cleanup in the register.

## Dependencies on subsequent phases

[Phase 17 · Evaluation and Regression Testing](17-evaluation-and-regression-testing.md) depends on this result. Hand off due-time trace, lock outcomes, withdrawal observation and scheduler prerequisites.
