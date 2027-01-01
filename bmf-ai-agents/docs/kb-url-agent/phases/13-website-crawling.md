# Phase 13 · Website Crawling

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Execution rules](../MASTER_PROMPT.md)

## Objective

Import a bounded approved subtree while retaining single-page defaults.

## Scope

Opt-in public directory traversal. Preserve behavior outside this phase.

## Prerequisites

Verify [Phase 12](12-knowledge-assignment-and-sharing.md) and earlier evidence. MVP verified and explicit crawl budget policy defined.

## Existing functionality to reuse

Existing discover function, root checks and job lifecycle. Check the [inventory](../AUDIT.md) against the current revision.

## Relevant files and modules

[storage/research_urls.py](../../../../services/ai_agent/storage/research_urls.py), [rag/url_fetch.py](../../../../services/ai_agent/rag/url_fetch.py), [web/src/research-collections.tsx](../../../../web/src/research-collections.tsx)

Also inspect [rag/requirement_parser.py](../../../../services/ai_agent/rag/requirement_parser.py).

## Detailed implementation steps

1. Preview the root and require confirmation of directory, depth, page count and cumulative limits.
2. Traverse breadth first with canonical visited keys.
3. Validate every child and persist page outcomes and remaining budget across retries.
4. Separate candidate parsing from discover, which fetches its input. Reuse approved bytes to avoid an extra root request. Enforce the narrower of the confirmed directory and policy at every level. Count retries against persisted limits.

## Backend requirements

Apply server caps on pages, depth, bytes, rate, concurrency and elapsed time. Stop at the first exhausted budget.

## Frontend requirements

Show proposed scope, counts, skipped reasons, cancel and partial completion.

## Database requirements

Persist frontier, depth and unique page links. Reuse existing per-page ingestion.

## Security requirements

Restrict to approved directory and origin. Respect publisher restrictions and reject redirects. Do not follow connector links. Apply the [security controls](../SECURITY.md).

## Automated tests

Use a cyclic fixture with duplicates, external links, timeouts and interrupted traversal. Assert exact fetch set.

## Manual verification

Compare single mode with depth one, then cancel and inspect partial results.

## Acceptance criteria

No request escapes the confirmed boundary or budget and successful child citations retain their own URLs.

Root depth is zero and counts as a page. Test depth zero, sibling directories, fragments, cycles, truncation at 256 collected links and 50 returned candidates, cancellation and resume without extra reads.

## Regression checks

Run URL and storage including discovery limits and single-page tests. Use the [evaluation matrix](../EVALUATION.md).

## Definition of done

Fixture checks, manual verification and regressions pass. Record the acceptance result and evidence before advancing. Stop on any missing required check.

## Required verification evidence

Visited URL fixture list, budget totals and resume log. Include revision, commands, environment, evidence level, outcomes, skips and cleanup in the register.

## Dependencies on subsequent phases

[Phase 14 · Authentication and Enterprise Sources](14-authentication-and-enterprise-sources.md) depends on this result. Hand off visited URL fixture list, budget totals and resume log.
