# Phase 20 · Advanced Website Crawling UI and Progress Monitoring

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Commands](../MASTER_PROMPT.md) · [Security](../SECURITY.md) · [Evaluation](../EVALUATION.md)

## Objective

Give owners a usable website crawl workspace from discovery through recovery. Preserve single-page imports, the small directory crawl and existing Source tools.

## Prerequisites

Verify [Phase 19](19-full-website-discovery-and-crawling-engine.md) and earlier evidence. Freeze the capabilities response, inventory cursor, selection version, job transitions and error contract. Confirm the current Source tools changes are present in the target revision.

## Architecture

Extend System Agent details with Sources, Website Crawl, History and Settings views. Keep one account-scoped source selection and job monitor across views. Drive available controls from server capabilities. Keep Settings limited to available owner preferences until Phase 21.

## Relevant files

Review `web/src/{system-detail.tsx,url-sources.tsx,agents.css,api.ts,research-collections.tsx}`, `web/tests/{workspace,recovery}.spec.ts`, `tests/web_fixture.py` and `services/ai_agent/routes.py`. Reuse UrlSources, SourceTools and CrawlOptions where their semantics match.

## Frontend

1. Keep Sources as the default. Allow single-page and website modes for approved public sources. Keep enterprise sources on their existing connector workflows. Show the effective directory separately from the seed.
2. Offer Automatic, llms.txt, sitemap and internal links only when supported. Validate include and exclude paths, page count, depth, rate and byte or time budgets against server limits. Show field errors and preserve edits on rejection.
3. Discover only on explicit action. Show a searchable paginated inventory with URL, provenance, eligibility and exclusion reason. Distinguish selecting the current page from selecting all eligible results across pages. Show selection count, limits and expiry before confirmation. Invalidate a preview on scope, source, selection or policy change.
4. Separate discovery progress from indexing. Render discovered, excluded, selected, pending, running, imported, unchanged, duplicate, failed, skipped and cancelled counts. Show a percentage only with a stable denominator. Keep per-page results and reasons available in History.
5. Support pause, resume, cancellation and eligible retries. Disable duplicate actions while awaiting acknowledgement. Recover active jobs on reload and refresh after a lost connection. Restore keyboard focus and announce meaningful transitions. Use compact mobile rows with wrapping URLs.

## Backend

Return allowed transitions and monotonic snapshot versions. Ignore stale polling responses, stop polling terminal jobs and clear cached results on account change. Reuse the Phase 19 idempotency key when recovering a lost acknowledgement. A conflict requires fresh status before another action. Keep selection and confirmation checks server-side.

## Database migrations

No schema change expected. Use Phase 19 durable snapshots for reload. If a missing field prevents recovery, document its ownership, add a compatible migration and repeat populated upgrade and restore checks before exposing it.

## Security requirements

Render titles, URLs and errors as inert text. Never load publisher assets during rendering. Prevent cross-account previews, history and stale selections. Keep credential fields absent and deny management actions independently of UI visibility.

## Automated tests

Run the web build and `RUN_AI_WEB=1 AI_WEB_GREP='Website Crawl|Research collections' bash scripts/check-ai-rag.sh`. Extend the fixture for multiple inventory pages, stale selection, double confirmation, out-of-order responses, keyboard navigation, mobile width, lost connection, revoked access and account switching. Ensure new test names match the filter and verify discovery counts.

## Manual verification

On desktop and mobile use the synthetic Backstage directory. Exclude next-version pages, select two siblings across result pages, preview, start, pause, reload and resume. Compare History with the worker report. Cancel a second run. Repeat a single-page import and check the original citation.

## Acceptance criteria

One confirmation starts one job. Each selected URL has one current state, and the sum equals the selection count. A stale preview cannot start work. Reload restores the correct owner and run. Existing imports, collections and history remain usable.

## Definition of done

Record browser versions, viewport and keyboard results, test IDs, sanitized screenshots, counter reconciliation and skipped paths. Update the register before Phase 21.
