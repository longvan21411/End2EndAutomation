# Phase 19 · Full Website Discovery and Crawling Engine

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Commands](../MASTER_PROMPT.md) · [Security](../SECURITY.md) · [Evaluation](../EVALUATION.md)

## Objective

Let an owner discover documentation beyond a landing page's directory, review a finite inventory and import selected pages with their original URLs. Keep existing single-page and Phase 13 small crawls unchanged.

## Prerequisites

Verify [Phase 18](18-production-readiness.md) including the live matrix and operations approval. Recheck migrations 061–068, owner isolation, preview expiry, worker recovery, duplicate handling and original file reconciliation. Agree operator limits and publisher permissions before enabling a new discovery method.

## Architecture

Follow the [documentation scenario](../IMPLEMENTATION_PLAN.md#documentation-scenario). A saved source has a seed, a separately approved same-origin content directory, narrower include/exclude rules and optional exact index URLs. Discovery produces a versioned inventory. An expiring selection preview binds a subset to an import job. Keep the role management-only and reuse the existing consumer, page pipeline and Research retrieval.

## Relevant files

Under `services/ai_agent/` inspect `routes.py`, `config.py`, `storage/{website_crawl,kb_crawl,kb_jobs,research_urls}.py`, `rag/{url_fetch,requirement_parser,ingest}.py`, `run_website_crawl.py` and `kb_worker_health.py`. Update [API](../API_DESIGN.md) and [data model](../DATA_MODEL.md) contracts with implemented behavior. Cover `tests/test_website_crawl.py` and `tests/test_research_recovery.py`.

## Backend

1. Keep legacy limits of ten reads, depth two and 120 seconds on the existing path. Introduce an opt-in website mode with validated server ceilings for unique pages, depth, index recursion, links, attempts, bytes, wall time, host rate and concurrent work. Reject excessive requests before fetching.
2. Require explicit discovery authorization. Automatic mode tries approved llms.txt Markdown links, approved sitemap indexes and then bounded breadth-first HTML links. Support explicit method selection. Skip unconfigured methods, expose incomplete inventories and stop on policy denial. Track provenance. Parse XML without external entities or network access. Keep parsing and response sizes bounded.
3. Resolve links against the referring URL. Apply strict public URL validation, the approved directory, include rules and then exclusions. Deduplicate by validated URL, handle cycles and record skipped reasons. Keep distinct origins separate. Respect publisher restrictions. Never treat index or navigation text as approval.
4. Expose owner-scoped discovery, paginated inventory, preview, confirmation, job status and control operations under the existing Website Crawl API. Discovery writes no documents. Bind confirmation to owner, source version, policy, inventory version, selected IDs, limits and expiry. Reject substitutions and stale tokens. Preserve idempotent receipts and require a fresh preview for expired work.
5. Split long runs into bounded claims within worker lease limits. Checkpoint each page, enforce cumulative budgets across resumes, account for retries and release claims fairly. Pause stops new reads, resume rechecks authorization, cancel fences late results. Retain completed pages. Retry failed pages only under valid approval. Reuse existing extraction, hashes, origin checks, indexing and publication. Preserve headings, code, tables and citations in supported formats.

## Frontend

Keep existing controls functional in `web/src/url-sources.tsx`. Define typed capabilities, inventory cursors, permitted transitions, progress counters and safe errors for Phase 20 in `web/src/api.ts`. Keep new controls hidden until implemented.

## Database migrations

Add an additive migration under `services/ai_agent/storage/migrations/` for source scope, inventory revisions, selection records, batch checkpoints and reservations. Enforce owner/source foreign keys, unique run and URL pairs and indexed due work. Preserve one active job per owner even while paused. Bind child visibility to the confirmed directory and current policy. Test replay over populated 068 data. Disable new intake and drain before reverting readers.

## Security requirements

Until Phase 21, require operator configuration for exact index exceptions outside approved roots. A metadata permission cannot authorize an import or sibling metadata. Preserve public DNS, TLS, no redirect, 2 MiB per response and isolated parser checks on every read. Recheck authority before publication. Never attach enterprise credentials to public discovery.

## Automated tests

Run `bash scripts/check-ai-rag.sh tests.test_website_crawl` and `bash scripts/check-ai-rag.sh research-recovery`. Add deterministic Backstage-shaped and second-host fixtures with more than ten pages, sibling directories, deep links, malformed indexes, repeated URLs, blocked paths, interrupted batches and stale leases. Assert exact transport calls, zero denied reads, correct citations and one publication per selected revision.

## Manual verification

In a disposable fixture discover from the Backstage-style landing page. Confirm a catalog sibling appears and next-version pages stay excluded. Select a subset, pause, restart the worker, resume and inspect citations. Cancel a second run and inspect retained results.

## Acceptance criteria

Every eligible fixture page appears once within budget. Every selected page has one explained outcome. No unselected page is indexed. Replaying confirmation or recovering a worker produces no extra revision. Truncation is visible.

## Definition of done

Record coverage, request and byte totals, restart and migration evidence, skips and cleanup. Verify legacy paths and publish the contract for Phase 20 before advancing.
