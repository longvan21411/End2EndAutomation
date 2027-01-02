# Phase 18 · Production Readiness

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Execution rules](../MASTER_PROMPT.md)

## Objective

Qualify the release and document operation, restore and rollback.

## Scope

Release assessment and operational rehearsal. Preserve behavior outside this phase.

## Prerequisites

Verify [Phase 17](17-evaluation-and-regression-testing.md) and earlier evidence. All earlier gates pass and an authorized representative environment, owners and backups are available.

## Existing functionality to reuse

Deployment, migration, reconciliation and worker procedures. Check the [inventory](../AUDIT.md) against the current revision.

## Relevant files and modules

[compose.yaml](../../../../compose.yaml), [migrate.py](../../../../services/ai_agent/migrate.py), [sync_research.py](../../../../services/ai_agent/sync_research.py), [reconcile_documents.py](../../../../services/ai_agent/reconcile_documents.py), [scripts/check-ai-release.sh](../../../../scripts/check-ai-release.sh)

Also inspect [scripts/check-ai-rag.sh](../../../../scripts/check-ai-rag.sh).

## Detailed implementation steps

1. Document configuration, least-privilege worker setup, alert ownership and recovery steps.
2. Rehearse upgrade, scheduler operation, restore and rollback in an isolated environment.
3. Verify approved live reads and issue a release decision without deploying implicitly.
4. Record the candidate image tag, originals mount, model cache, worker supervisor and external scheduler. Rehearse disabling admission, draining jobs, invalidating managed previews and restoring compatible readers before rollback.

## Backend requirements

Check worker health, queue lag, timeout rates, disable controls and readiness signals.

## Frontend requirements

Verify built application, operator diagnostics and owner experience after restart.

## Database requirements

Restore matched SQL, Chroma and originals backups and verify previous-version compatibility.

## Security requirements

Check credential rotation, revocation, log retention and emergency shutdown with authorized operators. Apply the [security controls](../SECURITY.md).

## Automated tests

Run Release checks, a scheduled batch, restart probes and post-restore authorization tests.

## Manual verification

Observe approved live public and enterprise imports, one scheduled refresh and an authorized citation after restart.

## Acceptance criteria

Every required live gate has current evidence, rollback works and the operations owner accepts the runbook. Otherwise report blocked.

Verify the release script with a local image and separate authorized live publisher checks. Require evidence for each enabled provider, schedule, withdrawal and post-restore access path.

## Regression checks

Repeat release smoke tests after restore and compare existing agent access with baseline. Use the [evaluation matrix](../EVALUATION.md).

## Definition of done

Fixture and authorized live checks, manual verification and regressions pass. Record the acceptance result and evidence before advancing. Stop on any missing required check.

## Required verification evidence

Live environment and provider matrix, runbook, restore timings and release decision. Include revision, commands, environment, evidence level, outcomes, skips and cleanup in the register.

## Dependencies on subsequent phases

No later phase. Reopen affected gates for any release-impacting change.
