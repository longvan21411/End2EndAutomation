# Phase 17 · Evaluation and Regression Testing

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Execution rules](../MASTER_PROMPT.md)

## Objective

Measure correctness, isolation and operational limits across all implemented paths.

## Scope

Cross-feature acceptance and defect correction. Preserve behavior outside this phase.

## Prerequisites

Verify [Phase 16](16-automatic-synchronization.md) and earlier evidence. Freeze a synthetic corpus, expected results, baseline and performance budgets.

## Existing functionality to reuse

Existing RAG runner and browser suites. Check the [inventory](../AUDIT.md) against the current revision.

## Relevant files and modules

[scripts/check-ai-rag.sh](../../../../scripts/check-ai-rag.sh), [tests/test_research_urls.py](../../../../tests/test_research_urls.py), [tests/test_research_collections.py](../../../../tests/test_research_collections.py), [web/tests/workspace.spec.ts](../../../../web/tests/workspace.spec.ts), [web/tests/recovery.spec.ts](../../../../web/tests/recovery.spec.ts)

Also inspect [tests/test_ai_team.py](../../../../tests/test_ai_team.py), [tests/test_research_recovery.py](../../../../tests/test_research_recovery.py), [tests/web_fixture.py](../../../../tests/web_fixture.py).

## Detailed implementation steps

1. Build the evaluation corpus and label every scenario.
2. Run baseline and candidate under matching conditions.
3. Investigate failures, fix scoped defects, rerun affected gates and record remaining live checks.
4. Capture exact test IDs, branch selection and skip reasons. Include registry partition, both preview directions, cross-origin duplicate, worker recovery and access loss during generation in the scorecard.

## Backend requirements

Measure retrieval, cancellation, throughput, retries and denied operations.

## Frontend requirements

Exercise keyboard use, errors, progress, history, assignments and citations in the built UI.

## Database requirements

Reconcile counts after interrupted jobs, restart and upgrade.

## Security requirements

Require zero cross-account disclosure, unintended actions or credential exposure. Apply the [security controls](../SECURITY.md).

## Automated tests

Execute the full EVALUATION.md matrix including provider, profile and failure scenarios and all new tests.

## Manual verification

Repeat the owner journey, denial journey and recovery drill with separate browser sessions.

## Acceptance criteria

Deterministic cases pass, observed metrics meet recorded budgets and no required regression remains unresolved.

Require the dedicated research-recovery mode and new 060 upgrade coverage. Demonstrate every new suite ran and report simulated publisher and model results separately.

## Regression checks

Compare shared RAG, full web suite and existing agent workflows with the Phase 01 baseline. Use the [evaluation matrix](../EVALUATION.md).

## Definition of done

Fixture checks, manual verification and regressions pass. Record the acceptance result and evidence before advancing. Stop on any missing required check.

## Required verification evidence

Versioned scorecard with denominators, timing distribution, failures and reruns. Include revision, commands, environment, evidence level, outcomes, skips and cleanup in the register.

## Dependencies on subsequent phases

[Phase 18 · Production Readiness](18-production-readiness.md) depends on this result. Hand off versioned scorecard with denominators, timing distribution, failures and reruns.
