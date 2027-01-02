# Phase 01 · Existing Implementation Audit

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Execution rules](../MASTER_PROMPT.md)

## Objective

Establish the baseline and identify exact gaps without changing runtime behavior.

## Scope

Read-only baseline and audit records only. Write only AUDIT.md and IMPLEMENTATION_STATUS.md.

## Prerequisites

Cleanly distinguish existing edits and identify disposable test dependencies.

## Existing functionality to reuse

Research register and the preliminary inventory. Check the [inventory](../AUDIT.md) against the current revision.

## Relevant files and modules

[agents/skills.py](../../../../services/ai_agent/agents/skills.py), [routes.py](../../../../services/ai_agent/routes.py), [storage/research_urls.py](../../../../services/ai_agent/storage/research_urls.py), [storage/research.py](../../../../services/ai_agent/storage/research.py), [storage/documents.py](../../../../services/ai_agent/storage/documents.py), [web/src/research-collections.tsx](../../../../web/src/research-collections.tsx)

## Detailed implementation steps

1. Trace the submitted URL through preview, confirmation, indexing, citation and sync.
2. Compare migrations and role registrations with the inventory.
3. Map every gap to one phase and record baseline failures in AUDIT.md.
4. Inventory existing UI entry points, provider payloads, worker enrollment and every reader of managed documents. Verify the dispatch branches in the test runner before reporting coverage.

## Backend requirements

Inspect approval and worker boundaries without changing handlers.

## Frontend requirements

Trace management and Research controls in a fixture session.

## Database requirements

Inspect migration head, ownership, preview uniqueness and role ID collisions using read-only metadata.

## Security requirements

Record only configuration presence and redacted IDs. Apply the [security controls](../SECURITY.md).

## Automated tests

Run Registry, URL and storage, and Collection access baselines. Identify skipped cases.

## Manual verification

Follow a fixture preview to its citation and compare visible controls for two accounts.

## Acceptance criteria

Every inventory row has evidence, a reuse decision and an assigned phase. Resolve blocking baseline failures or stop.

Record a conflict disposition for SYSTEM versus STEPS, owner/hash uniqueness, cross-purpose previews and sync withdrawal. Preserve an untouched baseline.

## Regression checks

Compare existing import and assignment behavior with the Research register. Use the [evaluation matrix](../EVALUATION.md).

## Definition of done

Fixture checks, manual verification and regressions pass. Record the acceptance result and evidence before advancing. Stop on any missing required check.

## Required verification evidence

Trace table, revision and baseline test totals. Include revision, commands, environment, evidence level, outcomes, skips and cleanup in the register.

## Dependencies on subsequent phases

[Phase 02 · System Agent Registration](02-system-agent-registration.md) depends on this result. Hand off trace table, revision and baseline test totals.
