# Website Crawl documentation crawling · Scorecard v2

2027-01-02 Bangkok · Local qualification · **Production release withheld**

The candidate uses the working tree based on ae04b3d. Local image `kb-url-phase23:ae04b3d-isolated` has ID `sha256:65150dd6c597e1b26a150a663720e8750db6e7531d8f00863cdf5f0bfb01085c`. The previous reader was `kb-url-phase18:0c270cb-local` (e2441bad7171). The local tests used synthetic publishers, disposable PostgreSQL and Chroma, local originals and cached embeddings. No live calls or deployment.

## Website inventory and retrieval

Run `bash scripts/check-ai-rag.sh website-crawl-scale`. The [v2 generator and labels](../../../tests/test_website_crawl_scale.py) use a fixed ordering without randomness. Concatenated fixture bodies have SHA-256 `7b15b5fe0af385ab0d1084714de2c212f58c035a67230189556182b939d4bcdc`. The test passed in 628.85 seconds.

| Check | Observed |
|---|---|
| Landing page, twenty branches, cycles and depth ten | 1,500/1,500 eligible across 15 inventory requests. Exactly one read per page. Zero reads of excluded, unrelated or nofollow targets. No publication during discovery |
| Change and incomplete run | Replaced the last URL with releases. Exact ordered match for 1,500/1,500 and 100/100 under the partial cap. One malformed index rejected and one denied second-origin request stopped |
| Four selected pages | Three unique documents at revision 1 and one duplicate. Expired claims during discovery and indexing rejected. Confirmation replay returned the same job with no extra work |
| Alice at k = 1 | Quartz catalog calibration and Cobalt template scaffold returned the expected source 2/2. Zero stale or wrong-origin references |
| Bob | Inventory denied 1/1 and empty searches 2/2. No observed disclosure |
| Shared answer controls | [v1 cases](SCORECARD_V1.md#frozen-cases) passed again, including the scripted unsupported query with no citations. Live model quality remains unknown |

One worker discovered 376,067 bytes in 616.04 seconds (2.43 pages/s) within the 3,600-second fixture limit. Worker step p50/p95 was 391.81/563.78 ms. No retries or timeouts in 1,500 reads. Four indexing steps took 3,454, 440, 1,052 and 982 ms. Queued cancellation took 51.59 ms and prevented further reads. Peak test process RSS was 474,068 KiB, excluding child processes and services. Elapsed time includes concurrent regressions. The test advanced publisher pacing between claims. This measures local processing with simulated transport. The browser selected all 1,500 pages and cancelled indexing on mobile. Full publication and reconciliation of all 1,500 pages remain unmeasured.

## Paired shared path

Run `bash scripts/check-ai-rag.sh tests.test_website_crawl.Acquisition.test_scorecard_v1` on ae04b3d and the working tree, then reverse order. Each run used fresh stores, the same host, Python environment, cached MiniLM model, 360/60 chunk settings, distance 1.30, one client and 154 bytes of HTML. Each required 20/20 correct document, source and revision matches at k = 1 and 2/2 denied reads.

| Build in run order | p50 ms | p95 ms | Queries/s | Cancel ms | Drain ms north / south | Peak KiB |
|---|---:|---:|---:|---:|---:|---:|
| Baseline A | 134.36 | 172.98 | 7.17 | 41.15 | 2909.85 / 559.62 | 467588 |
| Candidate A | 149.49 | 165.86 | 6.58 | 50.68 | 2390.18 / 728.55 | 468172 |
| Candidate B | 152.20 | 191.80 | 6.43 | 43.22 | 2421.21 / 671.30 | 468280 |
| Baseline B | 142.50 | 181.95 | 6.77 | 41.58 | 2383.98 / 665.40 | 467480 |

All four runs passed. Candidate throughput was 8.2% lower in pair A and 5.0% lower in pair B. Median latency increased in both pairs. The p95 moved in opposite directions. Two short pairs cannot isolate the cause. Investigate the slowdown under representative load before performance sign-off.

## Regression and recovery

The [rehearsal commands](EVALUATION.md#extension-rehearsal) and final selections below exited 0. Each Docker runner removed its disposable projects and volumes. Local candidate and rollback images were retained.

| Selection | Evidence |
|---|---|
| `.venv/bin/python -m unittest tests.test_ai_agent tests.test_ai_team.TeamTests tests.test_research_urls.Policy tests.test_ai_rag.OfflineTests tests.test_cd_gate.CDGateTestCase.test_dockerfile_security_compliance` | 22 passed, one opt-in live BMF skip |
| `bash scripts/check-ai-rag.sh` | 307 passed across 39 groups, zero skips. Includes 78 URL, collection and provider cases, existing profiles, chat and restart |
| `RUN_AI_WEB=1 bash scripts/check-ai-rag.sh` without a filter | 69 passed. All three opt-in skips passed separately in the Requirement, delegated policy and UI workspace selections. Both UI workspace Python tests passed. Additional scale journey passed 1/1 |
| Populated 068 and 060 upgrades | 3/3 per variant, migrations applied twice. Restore and verification took 33 and 36 seconds respectively. SQL digest matched across 14 tables including revisions, policy history, grants, assignments, schedules and pending jobs. Originals, vector checks, pinned access and denial passed. The restored website occurrence ran once with no duplicate handoff |
| `bash scripts/check-ai-release.sh kb-url-phase23:ae04b3d-isolated kb-url-phase18:0c270cb-local` | Fresh and restored worker health passed. One scheduled managed read per candidate store. A permitted citation remained searchable and the withdrawn page stayed hidden on the fresh candidate, previous reader and restored candidate. Restore and verification took 101 seconds |

### Failures and reruns

- The first candidate returned 503 during import. Isolated Python could not load parser dependencies from the user site. Installed them under the system prefix, added a non-root isolated import check and rebuilt. The two-image run passed.
- The initial browser count excluded the sitemap. Updated the expectation to 1,500 eligible plus one metadata row. The UI workspace setup initially used a restrictive file creation mask that prevented the non-root fixture from reading its app. The rerun with umask 022 passed. Existing frontend bundler warnings remain.
- The shared run emitted 11 psycopg connection warnings across multiple suites. Two nested Flask request tests lost the outer connection reference. Separate application contexts left zero open connections in teardown probes. Other suites' warnings remain unresolved.
- Rechecked with `bash scripts/check-ai-rag.sh tests.test_website_crawl.Acquisition.test_website tests.test_website_crawl.Acquisition.test_website_depth_and_expiry tests.test_website_crawl.Acquisition.test_rollback_guard tests.test_website_crawl.Acquisition.test_managed_assignment tests.test_research_collections.Collections.test_revoked_before_delivery`. All five passed without connection warnings. Simulated overdue work reported 90 seconds of lag and zero while paused. The guard refused active work and invalidated previews and selections after draining.

## Release decision

Local evidence covers the development scope. Production approval still requires the [Phase 18 operations record](OPERATIONS.md#live-acceptance-record), named operators, alert acknowledgement, accepted budgets on representative infrastructure, selected deployment images and a matched release backup. Rehearse credential rotation, shutdown, restore and rollback with operations. Obtain authorization for each live scope and provider before verifying discovery, sibling citations, exclusions, scheduled change, withdrawal and denied access. No release or deployment is authorized by this scorecard.
