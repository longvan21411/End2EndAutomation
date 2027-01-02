# Phase 21 · Approved URL Management and Administration

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Commands](../MASTER_PROMPT.md) · [Security](../SECURITY.md) · [Evaluation](../EVALUATION.md)

## Objective

Let authorized administrators manage approved public directories and exact discovery indexes without recreating containers. Allow individuals to request access and track decisions without obtaining administrative rights.

## Prerequisites

Verify [Phase 20](20-advanced-website-crawling-ui-and-progress-monitoring.md). Identify the deployment operator, delegated policy administrators and approved migration scope. Review every current reader of AI_RESEARCH_URL_ROOTS and SQL visibility policy before switching authority.

## Architecture

Provide one effective policy resolver shared by API, worker, scheduler and document readers. Keep legacy environment behavior until explicit operator cutover. In managed mode, use versioned database decisions inside an operator-controlled delegation boundary. A deployment kill switch overrides approvals. Preserve the [security controls](../SECURITY.md) for configuration, account ownership and enterprise connectors.

## Relevant files

Inspect `services/ai_agent/{config,routes,sync_research}.py`, `storage/{research_urls,website_crawl,kb_crawl,kb_jobs,kb_sync,documents,chat}.py` under that package, migrations defining ai_kb_visible, `compose.yaml`, `web/src/url-sources.tsx`, `tests/test_website_crawl.py` and `tests/test_research_recovery.py`.

## Frontend

Use Settings for a restricted directory list and separate exact index permissions. Owners submit a proposed directory with justification and see their own request state. Administrators review scope, overlapping rules and affected source counts. Support approve, reject, edit, disable, enable and remove with confirmation, reason and revision conflict handling. Keep an audit view and preserve the existing archive action for blocked sources.

## Backend

1. Separate policy administration from profile editing. Derive actor and tenant or deployment scope on the server. Require explicit delegation and prohibit self-approval. Reject unsupported destinations before storage. No validation request may fetch content.
2. Support paginated policy, request and audit endpoints with expected revisions and idempotent decisions. Validate exact metadata URLs separately from trailing-slash content directories. Reject overlapping rules that could silently restore a disabled subtree. A disabled or removed scope overrides broader grants until explicitly restored.
3. Commit the decision, policy generation and audit event together. Revalidate at every preview, claim, retry, scheduled read, activation and output. Reject stale snapshots after waits and invalidate pending approvals. Filter before ranking and again before delivery, including existing sessions and pinned collections.
4. Fail closed on unavailable managed policy. Never fall back silently to environment roots. Freeze affected jobs on revocation, retain history and require fresh authorization before resuming. Preserve unrelated copies and legacy Research ownership boundaries.

## Database migrations

Add policy, request, decision history and generation records with unique active scopes, actor references and operation timestamps. Dry-run a normalized import of existing roots, compare decisions and require explicit cutover. Preserve empty-root denial. Replace affected visibility functions and connection policy propagation consistently. Test migration replay and rollback with a revoked root. Before reverting to environment mode reconcile all denials and disable access if equivalence cannot be proved.

## Security requirements

Only deployment operators control delegation and emergency disablement. Protect state-changing routes using existing authentication and request checks. Restrict audit access and retain no credentials, private excerpts or arbitrary raw provider errors. Enterprise credentials and grants remain independent.

## Automated tests

Run the focused Website Crawl and Research URL suites, research-recovery and the Phase 20 browser selection. Add two owners, separate reviewer, revoked administrator, conflicting edits, duplicate submissions, overlapping directories and policy-store outage. Revoke during download and answer generation. Assert zero new denied fetches, publications or disclosures.

## Manual verification

Request the synthetic Backstage docs directory as an owner. Approve in a separate operator session. Verify a preview works without restart, while blog and unapproved index access remain denied. Disable the directory during import, inspect history and verify access loss from an old session.

## Acceptance criteria

The next operation after a committed change observes current policy in every process. Each decision has exactly one audit record. Neither self-approval nor rollback can widen access. Migration preserves the approved baseline.

## Definition of done

Record migration comparisons, decision and revocation evidence, operator recovery steps and regression totals. Update policy precedence in the runbook and register before Phase 22.
