# Phase 05 · URL Management UI

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Execution rules](../MASTER_PROMPT.md)

## Objective

Manage saved sources from the System Agent details panel.

## Scope

Saved-source controls without acquisition. Preserve behavior outside this phase.

## Prerequisites

Verify [Phase 04](04-url-management-api.md) and earlier evidence. CRUD response and error contracts pass.

## Existing functionality to reuse

Agent detail layout, API client and Research controls. Check the [inventory](../AUDIT.md) against the current revision.

## Relevant files and modules

[web/src/agents.tsx](../../../../web/src/agents.tsx), [web/src/api.ts](../../../../web/src/api.ts), [web/src/research-collections.tsx](../../../../web/src/research-collections.tsx), [web/tests/workspace.spec.ts](../../../../web/tests/workspace.spec.ts)

## Detailed implementation steps

1. Add a scoped source panel with empty, loading and failure states.
2. Bind name and URL fields to the API and preserve field errors.
3. Confirm archive impact and recover stale edits by reloading.
4. Extract shared presentation and request state from the Research panel where practical. Keep its existing URL, page ID and file path payloads intact. Separate source ownership from profile editing permissions.

## Backend requirements

Use existing endpoints without adding a second storage path.

## Frontend requirements

Support keyboard navigation, focus return, labels and visible status. Keep fetch, crawl and scheduling disabled.

## Database requirements

Reload server records after save and page refresh.

## Security requirements

Avoid local credential storage, raw HTML and disclosure of hidden sources. Apply the [security controls](../SECURITY.md).

## Automated tests

Add Playwright cases for two URLs, invalid input, conflict, archive and restricted account.

## Manual verification

Navigate by keyboard, inspect the submitted JSON and reload the page.

## Acceptance criteria

Each URL round-trips independently and disabled actions trigger no request.

Verify an individual without agent-admin rights can manage their own allowed URLs and cannot assign a profile. Check both tabs with roots disabled.

## Regression checks

Run Web and reopen existing Research and Agent Management tabs. Use the [evaluation matrix](../EVALUATION.md).

## Definition of done

Fixture checks, manual verification and regressions pass. Record the acceptance result and evidence before advancing. Stop on any missing required check.

## Required verification evidence

Browser trace with synthetic values and accessibility observations. Include revision, commands, environment, evidence level, outcomes, skips and cleanup in the register.

## Dependencies on subsequent phases

[Phase 06 · Security and Access Control](06-security-and-access-control.md) depends on this result. Hand off browser trace with synthetic values and accessibility observations.
