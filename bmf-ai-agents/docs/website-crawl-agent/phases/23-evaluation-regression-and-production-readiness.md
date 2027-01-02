# Phase 23 · Evaluation, Regression and Production Readiness

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Commands](../MASTER_PROMPT.md) · [Security](../SECURITY.md) · [Evaluation](../EVALUATION.md)

## Objective

Qualify the extended documentation crawler for release with reproducible evidence of completeness, access isolation, resource use and recovery. Issue a release decision for the specific candidate.

## Prerequisites

Verify [Phase 22](22-incremental-synchronization-and-knowledge-coverage.md) and all previous gates. Review the [Phase 17 scorecard](../SCORECARD_V1.md) and [Phase 18 operations record](../OPERATIONS.md). Obtain approved performance budgets, representative infrastructure, named owners, a previous image, a matched backup and explicit authorization for each proposed live check. Report missing gates immediately.

## Architecture

Keep the evaluation harness isolated from production. Version a deterministic generator, expected inventory, revision manifest and query labels alongside tests. Separate simulated transport and model results from disposable service, browser and authorized live observations. Reference the image digest, commit and settings in a new scorecard.

## Relevant files

Use `scripts/{check-ai-rag.sh,check-ai-release.sh,website-crawl-status.sql,website-crawl-quiesce.sql}`, `tests/{test_website_crawl,test_research_recovery,test_research_collections,release_fixture,web_fixture}.py`, `web/tests/{workspace,recovery}.spec.ts`, `compose.yaml`, `services/ai_agent/{run_website_crawl,sync_research,reconcile_documents}.py` and the existing operations and evaluation guides.

## Backend

Generate at least 1,500 eligible Backstage-style documentation pages plus excluded paths, deep links, cyclic references, repeated content, inaccessible pages and malformed metadata. Include a second unrelated documentation site, disjoint owners and profiles, a changed inventory and a deliberately incomplete one. Freeze expected outcomes before running.

Compare baseline and candidate on matching hardware, cache state, concurrency, model and corpus for shared paths. Measure new paths against agreed targets. Record discovery recall, unauthorized requests, unique indexed pages, duplicate outcomes, supported citations at a declared k, abstentions and stale results. Report p50/p95 latency, throughput, lag, retry and timeout rates, cancellation delay, bytes, peak memory and recovery time. Separate simulated clock tests from real elapsed throughput.

## Frontend

Exercise the built application on desktop and mobile. Check keyboard access, inventory pagination, progress under load, cancellation, reconnects, approval audit, schedule changes, coverage and post-restore citations. Verify ordinary user, administrator and denied sessions separately.

## Database migrations

No feature migration planned. Upgrade a populated pre-extension store twice and repeat the populated 060 recovery path. Capture SQL, Chroma and originals at a consistent boundary. Restore into a second project. Compare checksums, page revisions, policy history, pending jobs, schedules, grants, pins and authorized vector counts. Test rollback with writers stopped and previously revoked pages still inaccessible.

## Security requirements

Repeat all [security boundaries](../SECURITY.md) including policy loss during work and answer delivery. Require zero out-of-scope reads, cross-account disclosures, exposed credentials, unintended actions or duplicate active jobs. Keep live checks out of default CI. Collect only sanitized artifacts.

## Automated tests

1. Run the full [regression matrix](../EVALUATION.md), including registry, providers, existing agent profiles, `bash scripts/check-ai-rag.sh` and separate `bash scripts/check-ai-rag.sh research-recovery`. Confirm all new suites actually run.
2. Run the generator and scale suite through the test runner, documenting exact selectors, seed, budgets and failures. Repeat interruption during discovery, indexing and scheduler handoff. Investigate recurring database warnings and unexplained regressions.
3. Run `RUN_AI_WEB=1 bash scripts/check-ai-rag.sh` without a grep filter and exercise opt-in workspaces separately. Run `bash scripts/check-ai-release.sh "$CANDIDATE" "$PREVIOUS"` with local images. Extend the previous-reader rehearsal to managed documents and revocations. Verify fresh and restored worker health and a nonempty scheduled batch.

## Manual verification

With explicit authorization, observe discovery and a bounded import on the approved Backstage scope or approved equivalent. Check a sibling page citation, exclusion, scheduled change, withdrawal, recovery and denied access. Repeat for each enabled provider within its supported mode. Rehearse credential rotation, admission shutdown, draining, preview invalidation, restore and rollback with operations. Record duration and alert acknowledgement.

## Acceptance criteria

All deterministic labels match, security violations are zero, measured budgets pass and rollback preserves access restrictions. Every required live check has current evidence. Unknown, skipped or failed required checks block release. Record optional exclusions and responsible approvers.

## Definition of done

Publish a versioned scorecard with denominators, exact commands, failures, reruns and cleanup. Update monitoring, rollback and restore procedures. Obtain runbook acceptance and record the release decision in the register. Deployment requires separate authorization. Reopen affected gates after release-impacting changes.
