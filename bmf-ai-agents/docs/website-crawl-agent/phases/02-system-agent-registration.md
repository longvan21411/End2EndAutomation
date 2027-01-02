# Phase 02 · System Agent Registration

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Execution rules](../MASTER_PROMPT.md)

## Objective

Expose exactly one internal Website Crawl Agent and preserve current profile grants.

## Scope

Role metadata and catalog visibility only. Preserve behavior outside this phase.

## Prerequisites

Verify [Phase 01](01-existing-implementation-audit.md) and earlier evidence. Resolve any website_crawl profile collision before reserving the ID.

## Existing functionality to reuse

SYSTEM map, skill manifest and role metadata conventions. Check the [inventory](../AUDIT.md) against the current revision.

## Relevant files and modules

[agents/skills.py](../../../../services/ai_agent/agents/skills.py), [agents/registry.py](../../../../services/ai_agent/agents/registry.py), [agents/system/research.py](../../../../services/ai_agent/agents/system/research.py), [web/src/agents.tsx](../../../../web/src/agents.tsx)

Also inspect [agents/contracts.py](../../../../services/ai_agent/agents/contracts.py), [storage/management.py](../../../../services/ai_agent/storage/management.py), [tests/test_ai_team.py](../../../../tests/test_ai_team.py).

## Detailed implementation steps

1. Define the proposed agents/system/website_crawl.py metadata, version and dependencies.
2. Add the role with descriptive metadata only.
3. Check profile validation, version fingerprints and activity rendering.
4. Define the explicit management-only set from [architecture](../ARCHITECTURE.md). Keep SKILLS empty and place management actions outside planner dispatch. Extend the contract test to prove disjoint, exhaustive role coverage.

## Backend requirements

Keep management actions outside chat routing and reject grants that enable them.

## Frontend requirements

Show one System Agents detail card with dependencies and disabled future actions.

## Database requirements

Compare existing saved configurations before and after registration. Avoid automatic grant changes.

## Security requirements

Prevent a User Agent from claiming the reserved role or invoking acquisition. Apply the [security controls](../SECURITY.md).

## Automated tests

Test reserved ID, catalog uniqueness, skill serialization and unchanged planner choices.

## Manual verification

Open both agent tabs and inspect an existing profile and a new session.

## Acceptance criteria

Exactly one system entry appears and no new selectable assistant or executable chat grant appears.

Prove both API and saved-profile grant attempts fail. Check the exact display name and ensure job activity is separate from model turns.

## Regression checks

Run Registry and Web plus profile smoke checks. Use the [evaluation matrix](../EVALUATION.md).

## Definition of done

Fixture checks, manual verification and regressions pass. Record the acceptance result and evidence before advancing. Stop on any missing required check.

## Required verification evidence

Catalog diff and two-tab observation. Include revision, commands, environment, evidence level, outcomes, skips and cleanup in the register.

## Dependencies on subsequent phases

[Phase 03 · Database and Data Model](03-database-and-data-model.md) depends on this result. Hand off catalog diff and two-tab observation.
