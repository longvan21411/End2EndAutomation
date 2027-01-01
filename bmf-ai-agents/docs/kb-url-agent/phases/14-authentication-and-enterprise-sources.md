# Phase 14 · Authentication and Enterprise Sources

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Execution rules](../MASTER_PROMPT.md)

## Objective

Import approved authenticated sources with per-account authorization.

## Scope

Explicitly configured connectors only. Preserve behavior outside this phase.

## Prerequisites

Verify [Phase 13](13-website-crawling.md) and earlier evidence. Provider fixtures and explicit connector allowlists exist.

## Existing functionality to reuse

Subject-scoped Confluence and SharePoint readers. Check the [inventory](../AUDIT.md) against the current revision.

## Relevant files and modules

[storage/confluence.py](../../../../services/ai_agent/storage/confluence.py), [storage/sharepoint.py](../../../../services/ai_agent/storage/sharepoint.py), [storage/research_sync.py](../../../../services/ai_agent/storage/research_sync.py), [config.py](../../../../services/ai_agent/config.py), [routes.py](../../../../services/ai_agent/routes.py)

Also inspect [web/src/research-collections.tsx](../../../../web/src/research-collections.tsx).

## Detailed implementation steps

1. Map entered provider URLs to approved connector identifiers.
2. Resolve grants for the current subject and reuse provider preview and confirmation.
3. Define the same constrained adapter interface for other approved enterprise sites and reject unconfigured providers.
4. Round-trip the configured Confluence /wiki/pages/viewpage.action?pageId= form or SharePoint base plus canonical encoded path. Convert to page_id or path for existing preview services. Keep enterprise crawling disabled.

## Backend requirements

Keep credentials in server configuration and bind preview to provider scope. Require fresh authorization on refresh.

## Frontend requirements

Offer only configured providers and safe reconnect guidance without token fields.

## Database requirements

Record provider and safe canonical citation separately from connector resource identifiers.

## Security requirements

No generic private-network exception or anonymous fallback. Block access on withdrawal and quarantine uncertain grants. Apply the [security controls](../SECURITY.md).

## Automated tests

Test synthetic grants for two subjects, wrong tenant, expired grant, token rotation, denial and provider outage.

## Manual verification

Import one fixture per supported connector and revoke one subject before retrieval.

## Acceptance criteria

Every enabled connector passes isolation and redaction checks. Record missing live evidence for Phase 18.

Reject wrong provider, noncanonical path or extra parameters. Verify an expired access check suppresses disclosure without a chat-time fetch. Record unsupported intranet and SSO cases.

## Regression checks

Run Providers plus Collection access and public ingestion tests. Use the [evaluation matrix](../EVALUATION.md).

## Definition of done

Fixture checks, manual verification and regressions pass. Record the acceptance result and evidence before advancing. Stop on any missing required check.

## Required verification evidence

Per-provider authorization matrix and sanitized fixture results. Include revision, commands, environment, evidence level, outcomes, skips and cleanup in the register.

## Dependencies on subsequent phases

[Phase 15 · Versioning and Duplicate Detection](15-versioning-and-duplicate-detection.md) depends on this result. Hand off per-provider authorization matrix and sanitized fixture results.
