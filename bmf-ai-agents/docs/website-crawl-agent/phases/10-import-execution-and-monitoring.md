# Phase 10 · Import Execution and Monitoring

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Execution rules](../MASTER_PROMPT.md)

## Objective

Run approved imports asynchronously with visible, recoverable progress.

## Scope

Durable execution for confirmed imports. Preserve behavior outside this phase.

## Prerequisites

Verify [Phase 09](09-knowledge-processing-and-storage.md) and earlier evidence. Synchronous persistence and partial-write recovery are verified.

## Existing functionality to reuse

Document locks, sync worker pattern and monitoring UI. Check the [inventory](../AUDIT.md) against the current revision.

## Relevant files and modules

[sync_research.py](../../../../services/ai_agent/sync_research.py), [storage/research_sync.py](../../../../services/ai_agent/storage/research_sync.py), [storage/chat.py](../../../../services/ai_agent/storage/chat.py), [web/src/research-monitor.tsx](../../../../web/src/research-monitor.tsx), [web/src/api.ts](../../../../web/src/api.ts)

Also inspect [storage/database.py](../../../../services/ai_agent/storage/database.py), [storage/documents.py](../../../../services/ai_agent/storage/documents.py).

## Detailed implementation steps

1. Persist a job and return 202.
2. Claim with a bounded lease, revalidate preview before consuming it and checkpoint stages.
3. Handle cancellation, worker loss and retry using a durable result lookup before repeating side effects.
4. Use explicit short transactions and per-claim fencing. Run a separate supervised worker with bounded concurrency, lease renewal, graceful shutdown and a documented start command. Distinguish an expired preview from an already committed result.

## Backend requirements

For a configured local stack run `docker compose --profile website-crawl up -d --build website-crawl-worker`. This starts the API and its stores, waits for API health after migrations and runs one supervised consumer. The API alone accepts jobs but leaves them queued. Keep both processes on the same user configuration, URL roots, chunk settings and storage. Recreate both after changing policy.

The worker renews its 60-second lease every 15 seconds within a ten-minute window. On shutdown it stops claiming work and has 90 seconds to finish. After forced termination a replacement can reclaim expired work up to three total attempts. Check source history before retrying. Terminal failures need another preview and confirmation.

Use queued, running, succeeded, failed and cancelled states. Cap transient retries and require fresh approval after expiry.

## Frontend requirements

Poll with backoff, resume history on reload and expose safe stage, attempts, cancel and retry controls.

## Database requirements

Add job and event records with uniqueness and lease indexes. Fence expired workers before final writes.

## Security requirements

Scope every job read. Recheck access at execution and publication. Never renew an expired preview silently. Apply the [security controls](../SECURITY.md).

## Automated tests

Race identical requests, crash after commit, cancel mid-run and expire a queued preview.

## Manual verification

Reload during an import and inspect progress, terminal history and a controlled retry.

## Acceptance criteria

At most one revision is published per authorized intent and every job reaches an explained state after recovery.

Demonstrate recovery after a crash immediately after document activation. Confirm a stale worker cannot overwrite the winner and expired approval cannot initiate a fresh read.

## Regression checks

Run URL and storage and Web. Preserve synchronous Research behavior. Use the [evaluation matrix](../EVALUATION.md).

## Definition of done

Fixture checks, manual verification and regressions pass. Record the acceptance result and evidence before advancing. Stop on any missing required check.

## Required verification evidence

Job transition trace and duplicate-write counts. Include revision, commands, environment, evidence level, outcomes, skips and cleanup in the register.

## Dependencies on subsequent phases

[Phase 11 · Research Agent Integration](11-research-agent-integration.md) depends on this result. Hand off job transition trace and duplicate-write counts.
