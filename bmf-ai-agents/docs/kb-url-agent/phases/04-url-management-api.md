# Phase 04 · URL Management API

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Execution rules](../MASTER_PROMPT.md)

## Objective

Accept specific UI-supplied URLs through authenticated CRUD endpoints.

## Scope

Source configuration without fetches. Preserve behavior outside this phase.

## Prerequisites

Verify [Phase 03](03-database-and-data-model.md) and earlier evidence. Source persistence and revision conflict tests pass.

## Existing functionality to reuse

Flask blueprint, Pydantic models and Research URL syntax checks. Check the [inventory](../AUDIT.md) against the current revision.

## Relevant files and modules

[routes.py](../../../../services/ai_agent/routes.py), [schemas.py](../../../../services/ai_agent/schemas.py), [storage/research_urls.py](../../../../services/ai_agent/storage/research_urls.py), [config.py](../../../../services/ai_agent/config.py)

## Detailed implementation steps

1. Implement the Phase 04 API rows.
2. Validate supplied URLs against configured policy without opening sockets.
3. Add cursor pagination, revision preconditions and safe error mapping.
4. Use routes.owned, page and error with [the new contract](../API_DESIGN.md). Validate policy locally, including file kind. Prevent changing the identity of a previously indexed source.

## Backend requirements

Reject unknown fields and disabled providers or modes. Return scoped DTOs.

## Frontend requirements

Define typed request and response examples for the next phase.

## Database requirements

Persist only validated source settings and archive with revision checks.

## Security requirements

Derive principal from authentication. Hide foreign IDs and omit sensitive parameters. Apply the [security controls](../SECURITY.md).

## Automated tests

Test valid bodies, malformed URLs, duplicate create, stale update, paging and foreign archive with a transport spy.

## Manual verification

Create two allowed URLs via the fixture API and reload the list after editing one.

## Acceptance criteria

All CRUD paths enforce ownership and the transport spy observes zero fetches.

Test 415, individual-account denial, cursor continuation, stale If-Match and unsupported modes with no DNS or HTTP calls.

## Regression checks

Run URL and storage and verify legacy preview request contracts. Use the [evaluation matrix](../EVALUATION.md).

## Definition of done

Fixture checks, manual verification and regressions pass. Record the acceptance result and evidence before advancing. Stop on any missing required check.

## Required verification evidence

Redacted request matrix and no-fetch assertion. Include revision, commands, environment, evidence level, outcomes, skips and cleanup in the register.

## Dependencies on subsequent phases

[Phase 05 · URL Management UI](05-url-management-ui.md) depends on this result. Hand off redacted request matrix and no-fetch assertion.
