# Phase 06 · Security and Access Control

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Execution rules](../MASTER_PROMPT.md)

## Objective

Verify every new acquisition boundary before enabling network reads.

## Scope

Mandatory controls before external reads. Preserve behavior outside this phase.

## Prerequisites

Verify [Phase 05](05-url-management-ui.md) and earlier evidence. Inventory all management entry points and define allowed roots in fixtures.

## Existing functionality to reuse

PublicHTTPS, approved_root and account authorization. Check the [inventory](../AUDIT.md) against the current revision.

## Relevant files and modules

[rag/url_fetch.py](../../../../services/ai_agent/rag/url_fetch.py), [storage/research_urls.py](../../../../services/ai_agent/storage/research_urls.py), [config.py](../../../../services/ai_agent/config.py), [routes.py](../../../../services/ai_agent/routes.py)

Also inspect [rag/requirement_parser.py](../../../../services/ai_agent/rag/requirement_parser.py), [tests/test_research_urls.py](../../../../tests/test_research_urls.py).

## Detailed implementation steps

1. Centralize policy checks for source and operation.
2. Bind policy to owner and provider and recheck at execution.
3. Add transport limits, inert rendering and redacted failures to the shared contract.
4. Test the proposed preview-purpose guard and launch policy in isolation. Define deny-by-default eligibility for every read path in [security](../SECURITY.md). Repeat each test when the corresponding route becomes active.

## Backend requirements

Deny by default and require independently authorized worker context.

## Frontend requirements

Display safe denial messages and render excerpts as text.

## Database requirements

Store only validated URLs and sanitized audit metadata.

## Security requirements

Apply every applicable row of SECURITY.md. Keep future crawl and provider gates closed. Apply the [security controls](../SECURITY.md).

## Automated tests

Test disallowed inputs, mixed address answers, redirect rejection, policy removal and secret redaction using fake transports.

## Manual verification

Remove fixture permission between save and proposed fetch and inspect logs and UI.

## Acceptance criteria

Denied operations perform no outbound read and disclose no credentials or private content.

Use simulated DNS and transport to verify no connection on denied resolution, no second connection after redirect, and no content-triggered tool calls or external rendering.

## Regression checks

Run URL and storage plus Collection access. Confirm existing policy remains enforced. Use the [evaluation matrix](../EVALUATION.md).

## Definition of done

Simulated transport and fixture integration checks, manual verification and regressions pass. Record the acceptance result and evidence before advancing. Stop on any missing required check.

## Required verification evidence

Policy decision matrix, transport counts and redaction results. Include revision, commands, environment, evidence level, outcomes, skips and cleanup in the register.

## Dependencies on subsequent phases

[Phase 07 · URL Content Acquisition](07-url-content-acquisition.md) depends on this result. Hand off policy decision matrix, transport counts and redaction results.
