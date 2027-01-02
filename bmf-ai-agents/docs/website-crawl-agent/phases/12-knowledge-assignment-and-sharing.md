# Phase 12 · Knowledge Assignment and Sharing

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Execution rules](../MASTER_PROMPT.md)

## Objective

Enable eligible User Agents to consume selected private knowledge.

## Scope

Existing collection and profile assignment paths. Preserve behavior outside this phase.

## Prerequisites

Verify [Phase 11](11-research-agent-integration.md) and earlier evidence. Research citations and current profile resolution are verified.

## Existing functionality to reuse

Existing configuration-bound assignments and session fingerprint. Check the [inventory](../AUDIT.md) against the current revision.

## Relevant files and modules

[storage/research.py](../../../../services/ai_agent/storage/research.py), [storage/agent_versions.py](../../../../services/ai_agent/storage/agent_versions.py), [web/src/research-collections.tsx](../../../../web/src/research-collections.tsx), [web/src/playground.tsx](../../../../web/src/playground.tsx)

Also inspect [routes.py](../../../../services/ai_agent/routes.py), [tests/test_research_collections.py](../../../../tests/test_research_collections.py).

## Detailed implementation steps

1. Expose existing collection membership and eligible targets from source details.
2. Require admin authorization for assignment.
3. Revalidate profile configuration and invalidate stale sessions after removal.
4. Keep collection_targets and collection_pins admin checks. Verify the owner retains admin rights at consumption time. Exercise the ordinary personal library separately and ensure existing profile grants are unchanged.

## Backend requirements

Reuse collection updates and target resolution. Preserve review requirements.

## Frontend requirements

Show pinned revision, granted profile, exclusions and repin prompt.

## Database requirements

Use existing members and assignments without a second ACL table.

## Security requirements

Assignment never grants another account source access. Preserve general and reviewed-agent restrictions. Apply the [security controls](../SECURITY.md).

## Automated tests

Exercise two accounts, two profiles, configuration changes, admin loss and revocation during generation.

## Manual verification

Complete the single-page journey in REQUIREMENTS.md through restart and revocation. Use existing revision replacement for the refresh check.

## Acceptance criteria

Only the assigned eligible profile retrieves the source and revocation blocks further disclosure including stale sessions.

Check that a non-admin receives no assigned pins, a stale profile version fails closed and revocation does not remove unrelated personal documents.

## Regression checks

Run Collection access, Web and existing CFW and FLeaT isolation checks. Use the [evaluation matrix](../EVALUATION.md).

## Definition of done

Fixture checks, manual verification and regressions pass. Record the acceptance result and evidence before advancing. Stop on any missing required check.

## Required verification evidence

Account and profile matrix plus MVP journey trace. Include revision, commands, environment, evidence level, outcomes, skips and cleanup in the register.

## Dependencies on subsequent phases

[Phase 13 · Website Crawling](13-website-crawling.md) depends on this result. Hand off account and profile matrix plus MVP journey trace.
