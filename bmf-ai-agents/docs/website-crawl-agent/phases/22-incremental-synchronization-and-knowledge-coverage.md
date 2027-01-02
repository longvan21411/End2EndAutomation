# Phase 22 · Incremental Synchronization and Knowledge Coverage

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Commands](../MASTER_PROMPT.md) · [Security](../SECURITY.md) · [Evaluation](../EVALUATION.md)

## Objective

Keep authorized documentation current and show owners which pages are actually searchable. Distinguish a missing link from confirmed removal and loss of authorization.

## Prerequisites

Verify [Phase 21](21-approved-url-management-and-administration.md) and earlier gates. Reconcile current per-document schedules, source revisions and collection pins. Agree schedule intervals, change approval rules and evidence required for retirement.

## Architecture

Use the existing external scheduler and durable worker. A due source creates a bounded discovery run. Compare its inventory with the last complete run under the same scope and policy. Feed authorized changes through the existing revision and indexing path. Keep one scheduling authority per document.

## Relevant files

Inspect `services/ai_agent/sync_research.py`, `services/ai_agent/storage/{research_sync,kb_sync,kb_jobs,kb_crawl,documents,research}.py`, migration 068 and its enrollment trigger, `services/ai_agent/reconcile_documents.py`, `web/src/{url-sources,research-collections}.tsx`, `tests/test_website_crawl.py` and `tests/test_research_recovery.py`.

## Backend

1. Default website sync off. Bind an opt-in schedule to the owner, source revision, discovery methods, scope, exclusions, budgets and explicit permissions for adding or replacing pages. Check-only runs report candidates for review. Never expand a confirmed subset implicitly.
2. Extend the ten-document batch dispatcher with fair bounded source work. Coordinate manual imports, legacy checks and website claims. Suppress overlapping enrollment from the Phase 16 trigger. Fence late writes after cancellation, archive, policy change or schedule disablement. Preserve enterprise access revalidation deadlines.
3. Compare normalized URLs and content hashes. Publish new or changed pages only with authority. Preserve unchanged IDs, avoid duplicate active copies and retain origin-specific citations. Mark stale collection pins for review. Retry transient failures with bounded backoff.
4. Mark truncated, cancelled, failed or scope-changed runs incomplete for removal decisions. Never retire from absence alone. Require a complete comparable inventory plus confirmed publisher removal and authorized retirement. Immediately suppress access on verified policy withdrawal. Retain audit history and independently authorized copies.
5. Reconcile SQL eligibility, checksums, vectors and per-page outcomes after each batch. Provide owner-scoped summary and paginated changes with last attempt, last complete run, next due time and reason codes.

## Frontend

Add website scheduling and coverage to the existing workspace. Show the date and scope of the denominator. Calculate searchable coverage as distinct currently eligible URLs with a ready, intact, authorized revision divided by distinct eligible URLs in the last complete inventory under current scope. Display numerator and denominator, with unavailable for zero or unknown totals. Keep partial progress separate. Expose discovered, selected, skipped, duplicate, failed, pending, changed, removed and indexed counts with drill-down to pages, chunks, revision history and original citations.

## Database migrations

Add source schedule generation, next due time, run completeness, baseline reference and page observations with owner-scoped keys. Index due work and unique scheduled occurrences. Backfill existing sources with website sync disabled. Test trigger coexistence and rollback to per-document checks without duplicate enrollment.

## Security requirements

Recheck Phase 21 decisions at dispatch, fetch, commit and disclosure. Hide inaccessible URLs and counts from other owners. Never use a stale coverage snapshot as retrieval authority. Keep scheduled discovery within the confirmed host and budgets.

## Automated tests

Use mocked time and disposable stores. Run the focused Website Crawl, Research collections and recovery suites plus the Phase 20 browser selection. Compare two complete synthetic Backstage inventories and one partial run. Cover publisher outage, scope change, duplicate delivery, manual overlap, permission loss during indexing, retired pins and restart. Verify an unrelated documentation host and legacy schedules.

## Manual verification

Add a TechDocs page, revise one catalog page and remove a template from the synthetic index. Run check-only, review changes and authorize publication. Interrupt a later discovery and confirm missing pages survive. Verify confirmed removal separately and compare dashboard totals with search and citations.

## Acceptance criteria

One revision per approved change and none for unchanged pages. No retirement from partial discovery. A fixture with eight searchable URLs among ten eligible reports 8/10 and 80%. Disabled schedules cause no further reads. Stale pins cannot disclose retired evidence.

## Definition of done

Record before and after inventories, job counts, calculated coverage, restart results and scheduler ownership. Update the runbook and register, then freeze inputs for Phase 23.
