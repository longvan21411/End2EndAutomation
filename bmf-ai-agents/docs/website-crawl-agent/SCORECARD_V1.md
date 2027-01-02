# Website Crawl evaluation v1

2027-01-01 | Base `0c270cb` with local changes | [Phase 17](phases/17-evaluation-and-regression-testing.md) | **Verified with user sign-off**

Python 3.12, disposable Docker PostgreSQL and Chroma, local originals and cached MiniLM embeddings. Publishers, enterprise connectors and model replies were simulated. Chromium 1223 exercised the built web app. No live inference, customer data, scheduler deployment or shared migrations.

## Frozen cases

IDs below use `tests.test_website_crawl.Acquisition` unless qualified. In [test_scorecard_v1](../../../tests/test_website_crawl.py), U is `https://docs.example.org/manual/<run UUID>`. The import result binds a fresh document ID to each URL. Alice owns both documents. Bob must receive 404 for each. North and south label separate documents, with project and account isolation exercised separately by the assignment tests.

| Query | Expected result for Alice | Observed per run |
|---|---|---|
| Juniper satellite alignment | U/north, revision 1, antenna every nine days | 10/10 exact top-1 references |
| Juniper aquarium filtration | U/south, revision 1, coral filter monthly | 10/10 exact top-1 references |
| Juniper safety manual | Playground pinned manual at U, revision 1, chunk 0 | 1/1 supported citation |
| Calibration interval | Same pin, nine days | 1/1 supported citation |
| Saturn orbital eccentricity | No citations | 1/1 empty citation list |

`test_managed_playground` checks evidence and citations with scripted replies. Empty citations measure citation abstention only. Model accuracy and variance remain unknown. `tests.test_research_collections.Collections.test_evaluation_v1` scored 2/2 top-1, 2/2 grounded and 3/3 access checks in **each** of hybrid and forced keyword fallback for conflicting Orchid SYS-42 and SYS-420 labels.

## Operational observations

Run `bash scripts/check-ai-rag.sh tests.test_website_crawl.Acquisition.test_scorecard_v1` twice with fresh stores. The runner also includes it in the default suite. One client alternates two queries ten times. Nearest-rank p50 and p95 use sorted requests 10 and 19. Throughput uses summed request time. Drain covers confirmation through worker completion in import order. RSS is the Python process high-water mark, excluding services.

| Run | p50 ms | p95 ms | Requests/s | Cancel ms | Drain ms, north / south | Peak KiB |
|---|---:|---:|---:|---:|---:|---:|
| Isolated A | 105.62 | 122.20 | 9.18 | 36.50 | 1951.35 / 514.12 | 467528 |
| Isolated B | 110.37 | 133.34 | 8.87 | 33.06 | 1829.99 / 442.17 | 467468 |
| Shared A | 100.26 | 113.77 | 9.73 | 29.51 | 501.32 / 455.73 | 467540 |
| Shared B | 103.30 | 118.07 | 9.34 | 36.40 | 549.71 / 483.72 | 467508 |

Each run imported 154 HTML bytes. Both originals matched their hashes and both single-chunk documents passed the integrity check. Search errors and incorrect references were 0/20, denied reads 2/2, queued cancellation 1/1 and unexpected publisher reads after enqueue zero. The first isolated import took longer than subsequent imports. Keep isolated and shared timings separate. All four runs used the same checkout.

## Regression evidence

All commands below exited 0. Overlapping selections are reported separately. Compare the [Phase 01 baseline](AUDIT.md#phase-01-baseline-at-0c270cb) using the [matrix](EVALUATION.md). The first shared log lost four group totals to output truncation. The repeat captured all 39 groups and 11 psycopg connection ResourceWarnings. Their cause remains unresolved.

| Selection from repository root | Result |
|---|---|
| `.venv/bin/python -m unittest -v tests.test_ai_agent tests.test_ai_team.TeamTests tests.test_research_urls.Policy` | 17 passed, opt-in live BMF skipped, same as baseline |
| `bash scripts/check-ai-rag.sh tests.test_research_collections tests.test_research_urls tests.test_ai_rag.OfflineTests` | 30 passed, same as baseline |
| `bash scripts/check-ai-rag.sh` | 299 passed, zero skips on repeat. Includes Website Crawl, both providers, Git, React, UI/UX, Requirement, CFW, chat and restart checks |
| `bash scripts/check-ai-rag.sh research-recovery` | 3/3 as at baseline. Recovery.test_legacy, test_seed and test_restore cover populated 060 upgrade, cold restore, manifest integrity, owner citations, Bob denial and reindex |
| `RUN_AI_WEB=1 bash scripts/check-ai-rag.sh` with AI_WEB_GREP unset | 68 passed including both baseline Research journeys and seven Website Crawl journeys. Two opt-in workspaces skipped |
| `RUN_REQUIREMENT_WORKSPACE=1 AI_WEB_GREP='Requirement workspace private baseline' RUN_AI_WEB=1 bash scripts/check-ai-rag.sh` | 1 passed |
| `RUN_UI_WORKSPACE=1 bash scripts/check-browser-jobs.sh tests.test_ui_workspace` | 2 passed including browser coverage |
| `docker build -t kb-url-phase17:0c270cb-local .` then `bash scripts/check-ai-release.sh kb-url-phase17:0c270cb-local` | Image c96df46a7eeb passed non-root startup, smoke, restore to a second project, search, reindex, approval replay and metrics |
| `bash scripts/check-ai-rag.sh tests.test_website_crawl.Acquisition.test_duplicate_divergence tests.test_website_crawl.Acquisition.test_replacement_history` | 2/2 after adding the second-host case following the shared run |

Browser runs used CHROMIUM_PATH for the installed headless shell and LD_LIBRARY_PATH for its cached runtime libraries. Runners removed disposable projects and volumes. The local image remains available.

## Branch coverage

- `tests.test_ai_team.TeamTests.test_profile_configuration` and `tests.test_ai_chat.PostgresTests.test_manage_agents` reject Website Crawl grants and check the system role partition.
- `test_binding_and_refresh` rejects preview reuse in both legacy and managed directions. `test_duplicate_divergence` rejects identical content at mirror.example.org with 409 and no original ID. The same-host copy later diverges and the telescope query cites its own URL. `test_replacement_history` covers revision changes.
- `test_managed_assignment` checks Alice's CFW pin, unassigned FLeaT, Bob, stale sessions, repinning and revocation during generation. `test_stale` exercises stale data.
- `test_crawl`, `test_crawl_resume`, `test_race_and_commit_replay` and `test_reclaimed_job_rejects_late_failure` cover cycles, interruption, two concurrent submissions returning one job, one committed revision and stale workers.
- `test_cancel_retry_and_revocation`, `test_managed_sync`, `test_sync_disabled_during_read`, `test_enterprise_confluence` and `test_enterprise_sharepoint` cover retries, disabled schedules, access expiry, outage and denial. `tests.test_website_crawl.Extraction.test_limits` checks rejected input.
- [Workspace](../../../web/tests/workspace.spec.ts) selections `Website Crawl|Research collections` exercise untrusted labels, restricted readers, preview, progress, retry, history and assignments. [Recovery](../../../web/tests/recovery.spec.ts) includes keyboard submission, reload, failed history and broken citations.

## Acceptance

The user confirmed Phase 17 acceptance on 2027-01-01 after reviewing the reported gaps. The local record contains same-checkout measurements only. Phase 01 lacks a matching performance run and full-suite totals. The sign-off supplied no numeric budgets, matched baseline results or separate manual owner, denial and recovery notes.

Retain the connection warnings for follow-up. Phase 18 requires its own production readiness evidence.
