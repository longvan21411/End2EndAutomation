# Website Crawl Agent implementation register

The agent is now registered as `website_crawl`. Paths, commands and test names below use the current spelling for reruns. Historical image tags and base revisions retain their original values. The rename does not change phase approvals.

**21 of 23 verified.** Phase 18 awaits the live run details and operations sign-off. Phases 19–22 passed fixture verification. Phase 23 local qualification passed. Production release remains blocked. See [operations](OPERATIONS.md), [scorecard v1](SCORECARD_V1.md) and [audit](AUDIT.md).

[Commands](MASTER_PROMPT.md) · [Plan](IMPLEMENTATION_PLAN.md) · [Evidence rules](EVALUATION.md)

| Phase | Status | Minimum evidence | Result or blocker |
|---|---|---|---|
| [01 · Existing Implementation Audit](phases/01-existing-implementation-audit.md) | Verified | Fixture | [Evidence](#phase-01) |
| [02 · System Agent Registration](phases/02-system-agent-registration.md) | Verified | Fixture | [Evidence](#phase-02) |
| [03 · Database and Data Model](phases/03-database-and-data-model.md) | Verified | Fixture | [Evidence](#phase-03) |
| [04 · URL Management API](phases/04-url-management-api.md) | Verified | Fixture | [Evidence](#phase-04) |
| [05 · URL Management UI](phases/05-url-management-ui.md) | Verified | Fixture | [Evidence](#phase-05) |
| [06 · Security and Access Control](phases/06-security-and-access-control.md) | Verified | Simulated and fixture | [Evidence](#phase-06) |
| [07 · URL Content Acquisition](phases/07-url-content-acquisition.md) | Verified | Fixture | [Evidence](#phase-07) |
| [08 · Content Extraction and Cleaning](phases/08-content-extraction-and-cleaning.md) | Verified | Fixture | [Evidence](#phase-08) |
| [09 · Knowledge Processing and Storage](phases/09-knowledge-processing-and-storage.md) | Verified | Fixture | [Evidence](#phase-09) |
| [10 · Import Execution and Monitoring](phases/10-import-execution-and-monitoring.md) | Verified | Fixture | [Evidence](#phase-10) |
| [11 · Research Agent Integration](phases/11-research-agent-integration.md) | Verified | Fixture | [Evidence](#phase-11) |
| [12 · Knowledge Assignment and Sharing](phases/12-knowledge-assignment-and-sharing.md) | Verified | Fixture | [Evidence](#phase-12) |
| [13 · Website Crawling](phases/13-website-crawling.md) | Verified | Fixture | [Evidence](#phase-13) |
| [14 · Authentication and Enterprise Sources](phases/14-authentication-and-enterprise-sources.md) | Verified | Fixture | [Evidence](#phase-14) |
| [15 · Versioning and Duplicate Detection](phases/15-versioning-and-duplicate-detection.md) | Verified | Fixture | [Evidence](#phase-15) |
| [16 · Automatic Synchronization](phases/16-automatic-synchronization.md) | Verified | Fixture | [Evidence](#phase-16) |
| [17 · Evaluation and Regression Testing](phases/17-evaluation-and-regression-testing.md) | Verified | Fixture | [Scorecard v1](SCORECARD_V1.md). User confirmed acceptance on 2027-01-01 |
| [18 · Production Readiness](phases/18-production-readiness.md) | Blocked | Fixture and live | Local rehearsal passed. User reports live tests passed. [Run details and owner acceptance](OPERATIONS.md#live-acceptance-record) pending |
| [19 · Full Website Discovery and Crawling Engine](phases/19-full-website-discovery-and-crawling-engine.md) | Verified | Fixture | [Website fixtures](#phase-19) |
| [20 · Advanced Website Crawling UI and Progress Monitoring](phases/20-advanced-website-crawling-ui-and-progress-monitoring.md) | Verified | Fixture | [Workspace](#phase-20) |
| [21 · Approved URL Management and Administration](phases/21-approved-url-management-and-administration.md) | Verified | Fixture | [Policy](#phase-21) |
| [22 · Incremental Synchronization and Knowledge Coverage](phases/22-incremental-synchronization-and-knowledge-coverage.md) | Verified | Fixture | [Website synchronization](#phase-22) |
| [23 · Evaluation, Regression and Production Readiness](phases/23-evaluation-regression-and-production-readiness.md) | Blocked | Fixture and live | [Local checks passed, release pending](#phase-23-local-qualification) |

## Extension prerequisites

The user confirmed the Phase 18 live tests passed on 2027-01-01. Verification still requires supporting run details and operations owner acceptance in the [acceptance matrix](OPERATIONS.md#live-acceptance-record). Keep the Phase 17 sign-off and use the [paired local timings](SCORECARD_V2.md#paired-shared-path) to track performance. Approved budgets, manual evidence and recurring database warnings remain open. Planning adds no verification credit.

## Recording rules

Use Pending, In progress, Blocked, Verified or Reopened. Record simulated, fixture and live results separately. A Verified phase satisfies its own gates only. Stop at the first unresolved required gate. If evidence changes, reopen dependent rows and identify the earliest affected phase.

## Evidence entry template

Append one dated entry per attempt and link its heading from the row. Keep artifacts sanitized.

- Phase, revision, changed paths, environment and prerequisite checks
- Criterion, evidence level, command or manual steps, expected and observed results
- Exit codes, totals, failures, skips and evidence links
- Regression scope, cleanup, rollback observations and remaining risks
- Decision, blocker, responsible owner if known and next eligible action

## Phase 01

2027-01-01 · Base 0c270cb with local changes. [Baseline trace and conflict decisions](AUDIT.md#phase-01-baseline-at-0c270cb). Registry selection in EVALUATION.md passed 17 with opt-in live BMF skipped. `bash scripts/check-ai-rag.sh tests.test_research_collections tests.test_research_urls tests.test_ai_rag.OfflineTests` passed 30 and `bash scripts/check-ai-rag.sh research-recovery` passed all three checks. Browser selection in EVALUATION.md passed both journeys after selecting installed Chromium 1223 and its runtime libraries instead of missing 1260. Reviewed the fixture trace from preview to original URL citation, administrator assignment and reader isolation. All final commands exited 0. Temporary Docker projects removed. Static and fixture evidence only, simulated publishers. Verified for Phase 02.

## Phase 02

2027-01-01 · Base 0c270cb with local changes. Registered agents/system/website_crawl.py via agents/skills.py, updated the role editor, detail card and catalog tests. Catalog 15 → 16, no workflow step or grant, unchanged General, CFW and FLeaT configuration versions. Saved configuration and API tests reject acquisition grants. Registry command passed 17 plus one live skip. `bash scripts/check-ai-chat.sh` passed upgrade and 75 tests with one skip. RUN_AI_WEB=1 browser fixture with installed Chromium passed seven journeys covering both tabs, Website Crawl dependencies and disabled import, CFW session selection, editing, tokens, React and Research isolation. Reviewed observed controls and comparison of version fingerprints. Ruff and Prettier passed. Disposable services cleaned up, all final exits 0. Check external profile collisions before deployment. Verified for Phase 03.

## Phase 03

2027-01-01 · Base 0c270cb with local changes. Migration 061 and storage/website_crawl.py add owner-scoped single-source settings and page references. Fresh RAG fixture passed 30 baseline checks. New storage test initially omitted a required document status. Corrected the fixture and reran `bash scripts/check-ai-rag.sh tests.test_website_crawl` successfully. Composite ownership, uniqueness, revision conflicts and archive retention passed. Updated runner and recovery tests. `bash scripts/check-ai-rag.sh research-recovery` passed three checks covering populated 060, two migration runs, preserved preview and grants, cold restore to a separate project, both saved sources and an independent edit. Old assignment, citation and sync checks passed. See DATA_MODEL.md for display states. No live changes. Docker projects removed, final exits 0. Verified for Phase 04.

## Phase 04

2027-01-01 · Base 0c270cb with local changes. Added owned CRUD routes, typed settings validation, PATCH throttling and client shapes in API_DESIGN.md. `bash scripts/check-ai-rag.sh tests.test_website_crawl tests.test_research_urls` passed 11. Focused rerun after adding shared-token denial, name validation and PATCH throttling passed 3. Reviewed requests for two dynamic URLs, paginated reads, independent edits and archive. Unauthorized IDs returned 404, stale changes 409 and publisher DNS/fetch spies stayed idle. Legacy preview and import passed with simulated transport. Ruff passed. Disposable projects removed, final exits 0. Verified for Phase 05.

## Phase 05

2027-01-01 · Base 0c270cb with local changes. Added web/src/url-sources.tsx to the System Agent detail and revision-aware archive handling to api.ts. Reused existing Research styles and API paging. Chromium fixture `RUN_AI_WEB=1 AI_WEB_GREP="Website Crawl|Research collections|agent selection isolates" bash scripts/check-ai-rag.sh` passed all five journeys and the production build. Checked keyboard entry, focus, JSON payloads for two addresses, rejected destination, duplicate conflict and reload, edit, archive, reader isolation and disabled acquisition. Prettier passed, disposable project removed, exit 0. Verified for Phase 06.

## Phase 06

2027-01-01 · Base 0c270cb with local changes. See [decision matrix](SECURITY.md#phase-06-decision-matrix). SourceScope rechecks current policy on settings writes and denies all acquisition. Isolated preview scope comparisons reject purpose, identity, revision, provider and URL changes. No managed preview token is issued. Manual review of the simulated denial sequence confirmed an owner could archive after policy withdrawal, could not edit to a denied destination and saw an inactive policy label. No credential marker appeared in application output. Mixed DNS responses opened zero sockets and a redirect resulted in one request only.

Final runs on disposable projects with mocked publishers and installed Chromium 1223:

- `bash scripts/check-ai-rag.sh tests.test_research_collections tests.test_website_crawl tests.test_research_urls tests.test_ai_rag.OfflineTests` passed 35. Isolated policy selection passed 4.
- `bash scripts/check-ai-rag.sh research-recovery` passed legacy, seed and restore.
- `RUN_AI_WEB=1 AI_WEB_GREP="Website Crawl|Research collections|agent selection isolates" bash scripts/check-ai-rag.sh` built the UI and passed 6 journeys. Inert label and simulated policy withdrawal triggered no external resources.
- `bash scripts/check-ai-chat.sh` passed 1 upgrade and 75 checks with opt-in MCP Catalog skipped. Registry passed 17 with live BMF skipped. Ruff, Prettier and diff checks passed.

Final commands exited 0 and disposable projects were removed. No deployed credentials, publisher or shared database was used. Verified through 06 only. Phase 07 must bind real preview tokens and revalidate all publication and read paths before enabling acquisition.

## Phase 07

2027-01-01 · Base 0c270cb with local changes. Migration 062 binds owner previews to purpose, source and revision. Source acquisition rechecks policy and content and activates the page inside the document transaction. No legacy sync enrollment. Managed visibility requires a ready linked revision under the configured root. Tests assert returned fixture document IDs, two fetches for two previews before confirmation, no child fetches, 409 on supersession or replay, revision 1 on unchanged refresh, withdrawal and failed activation isolation. Initial synchronous API delivery is superseded by the job contract in Phase 10 when verified.

Disposable RAG runner passed 34 checks (tests.test_website_crawl, tests.test_research_urls, tests.test_research_collections) and five additional Acquisition and Data Explorer checks including a forced due legacy row and timeout. Chromium selection Website Crawl and Research collections passed six journeys, including two previews, confirmation and refresh with a simulated publisher. Final exits 0. Projects removed. No live publisher checked. Verified for Phase 08.

## Phase 08

2027-01-01 · Base 0c270cb with local changes. Versioned HTML extraction in the isolated requirement_parser preserves heading paths, numbered list order, table cells and preformatted indentation. The Juniper golden fixture produced four stable blocks and an inert instruction-like sentence. Preview matched stored excerpts. Invalid UTF-8, excessive hidden depth, empty and oversized output were rejected. Inspect DATA_MODEL.md for explicit reindexing.

First combined run exposed an unpublished managed revision and a synthetic test row in recovery. Corrected unconfirmed cleanup and fixture teardown. Rerun of `bash scripts/check-ai-rag.sh tests.test_website_crawl tests.test_research_urls tests.test_research_confluence tests.test_research_sharepoint tests.test_ai_rag.OfflineTests tests.test_ai_rag.Integration.test_upload tests.test_requirement_sources` passed all 48 including document format and enterprise fixture regression. Web build, formatting and local parser checks passed, final exits 0. Disposable stores removed. Verified for Phase 09.

## Phase 09

2027-01-01 · Base 0c270cb with local changes. Verified file checksum, exact Chroma IDs and SQL ordinal/locator parity before publication. Reconciliation hides damaged originals and explicit refresh rebuilds the revision. The cold restore fixture checks the same Quartz compass calibration guide digest, revision 1, one chunk, matching vector ID and an exact URL citation with publisher transport disabled. Injected original, vector and SQL failures, lost file and stale history checks passed. Atomic page activation prevents a commit gap.

The full suite first exposed an ambiguous CFW join, then a chat history mock and leaked fixture originals. Narrowed the join, updated the mock and scoped fixture cleanup to the test source. Final `bash scripts/check-ai-rag.sh` passed 280 checks across 39 groups, including restarts and upload/reindex. Separate research-recovery passed 3, history and collection selection passed 18, focused source and URL selection passed 22 and web fixture passed 7 journeys. All final exits 0. Disposable projects removed. No production restore or live inference. Verified for Phase 10.

## Phase 10

2027-01-01 · Base 0c270cb with local changes. Reviewed 01–09 evidence and rechecked managed acquisition, parser parity, publication and restart recovery. Migration 063, storage/kb_jobs.py, storage/website_crawl.py, routes, run_website_crawl.py and the URL sources UI implement durable imports. Rechecked current policy on receipt replay and approval expiry after recording fetch progress. Corrected the Compose profile dependency and documented worker startup in the guide.

Two concurrent confirmations returned one 202 receipt. The recorded stages were queued → checking → fetching → indexing → embedding → verifying → ready. A crash after activation left one job and revision 1, two publisher calls including preview and zero repeat writes. A reclaimed job succeeded on attempt two and ignored the stale failure. Expiry before download produced preview_expired with only the preview call. Transient fetch failure recovered on attempt two.

Fixture commands passed with exit 0 and no skips. Initial `bash scripts/check-ai-rag.sh tests.test_website_crawl` passed 17. Final `bash scripts/check-ai-rag.sh tests.test_website_crawl tests.test_research_collections tests.test_research_urls` passed 45 with one psycopg unclosed connection warning of undetermined origin. Separate `bash scripts/check-ai-rag.sh research-recovery` passed 3. Installed Chromium 1223 with `RUN_AI_WEB=1 AI_WEB_GREP='Website Crawl|Research collections' bash scripts/check-ai-rag.sh` passed 7 including synchronous Research and the guided reload during fetching, cancellation, fresh approval, revision 1 and both history outcomes. Ruff and Compose config for ai and website-crawl passed. Disposable stores removed. Simulated publishers and in-process fixture consumer only. No live deployment or rollback. Verified for Phase 11.

## Phase 11

2027-01-01 · Base 0c270cb with local changes. Reviewed 01–10 evidence and repeated import, replay, recovery and isolation. Migration 064 checks citation URL equality. Retrieval, history and Playground validate the managed chunk and page before returning content. Chat, Research and Playground share a source link with revision and chunk.

| Playground fixture | Observed citation |
|---|---|
| Juniper safety manual | Exact imported HTTPS URL, revision 1, chunk 0 |
| Calibration interval | Nine days, same URL, revision 1, chunk 0 |
| Saturn orbital eccentricity | None |

Simulated answers and publisher. Zero publisher calls during questions. Altering the citation URL with the same document ID suppressed history including answer text. Focused check-ai-rag.sh with managed_playground, managed_history, tests.test_research_collections and tests.test_ai_rag.OfflineTests passed 23. Full `bash scripts/check-ai-rag.sh` passed 286 in 39 groups including synthesis and restarts. Chromium 1223 with RUN_AI_WEB=1 and AI_WEB_GREP='Website Crawl|Research collections' passed 7 including exact link and excerpt. Exits 0, no skips. Disposable stores removed. Verified for Phase 12.

## Phase 12

2027-01-01 · Base 0c270cb with local changes. Phase 11 passed. Source details reuse ResearchCollections, current administrator targets and the existing collection update route. storage/research.py reports stale managed pins separately from eligible members. No new grants or ACL tables.

| Fixture | Result |
|---|---|
| Alice administrator, assigned CFW | Cited revision 1. Refresh excluded the stale pin and invalidated the session. Explicit repin restored revision 2. |
| Alice with unassigned FLeaT, Bob with CFW, Alice after admin loss | No assigned evidence. Prior chat denied after admin loss. |
| Revocation during generation | HTTP 403, no answer text or stale session. Personal document remained until source archive. |
| Recovery profile | Saved two URLs, confirmed one, assigned it, cited Quartz before and after restore with publisher disabled. Unrelated personal document remained usable. |

`bash scripts/check-ai-rag.sh tests.test_website_crawl.Acquisition.test_managed_assignment tests.test_research_collections tests.test_ai_rag.OfflineTests` passed 22 including configuration, profile isolation and review checks. Two psycopg unclosed connection warnings remain unexplained. Separate `bash scripts/check-ai-rag.sh research-recovery` passed 3. Chromium 1223 RUN_AI_WEB=1 AI_WEB_GREP='Website Crawl|Research collections' initially missed the upload limit alert during refresh. Waited for the upload input to be enabled and all 7 passed including FLeaT assignment from source details. Build, Ruff and diff checks passed. Final exits 0, no skips, disposable stores removed. Simulated publishers and model responses only. No deployment. Verified for Phase 13.

## Phase 13

2027-01-01 · Base 0c270cb with local changes. Reviewed earlier evidence and repeated the Phase 12 assignment and recovery checks. Migration 065 initially failed with SyntaxError. Repaired the visibility function, bound crawl options atomically in storage/research_urls.py and website_crawl.py, and connected source controls in web/src/url-sources.tsx. Single-page preview remains the default. The opt-in policy permits depth 0–2 and 1–10 reads including retries, 2 MiB per read, one active job per owner, one request per second and a 120-second download window including queue time.

| Controlled fixture | Observation |
|---|---|
| tests/test_website_crawl.py, depth one | Preview root, then root, a, a under a unique directory at https://docs.example.org/manual/. Retry used three job reads of four and charged root bytes plus child bytes plus 2 MiB. Citation ended in /a. No sibling, external, nofollow, duplicate or deeper request. |
| Interrupted lease | After root commit, attempt two resumed at one, two, three in breadth-first order. Four job reads of four, no root replay. Expired budget permitted zero reads. Depth zero used one. Parser collected 256 links and returned 50 candidates. |
| Chromium workflow in web/tests/workspace.spec.ts and tests/web_fixture.py | Previewed /manual/tree/ at depth one. Confirmation retained two reads despite an edit to three. Root and first completed with page limit shown. New preview allowed three reads. Cancelled during second child and inspected two ready pages. Immediate single-page preview succeeded. |

Browser launch initially lacked shared libraries. With cached Chromium 1223 libraries, the first run exposed a 409 after cancellation. Scoped document locks to each page in storage/kb_crawl.py and added immediate preview coverage. Final checks on disposable PostgreSQL and Chroma with simulated publishers and models all exited 0 with no skips.

- `bash scripts/check-ai-rag.sh tests.test_website_crawl tests.test_research_collections tests.test_research_urls tests.test_research_confluence tests.test_research_sharepoint tests.test_ai_rag.OfflineTests` passed 67. Two previously observed psycopg unclosed connection warnings remain unexplained.
- `bash scripts/check-ai-rag.sh research-recovery` passed 3, including populated upgrade and restore.
- `RUN_AI_WEB=1 AI_WEB_GREP='Website Crawl|Research collections' bash scripts/check-ai-rag.sh` with CHROMIUM_PATH and LD_LIBRARY_PATH passed 8 including build. Ruff, Prettier and whitespace checks passed.

Disposable services removed. No live import, deployment or shared database change. Phase 14 is next.

## Phase 14

2027-01-01 · Base 0c270cb with local changes. Rechecked Phase 13 and earlier public ingestion, assignment and recovery fixtures. Migration 066, storage/kb_connectors.py, website_crawl.py, kb_jobs.py, research_urls.py and routes.py bind configured account grants to previews and page access. web/src/url-sources.tsx uses the existing provider targets. Credentials stay server-side.

| Provider | Approved fixture | Rejection and withdrawal |
|---|---|---|
| Confluence Cloud | Configured cloud, site and space, page 123. Preview, worker, exact citation and refresh passed. | Wrong tenant, leading zero, extra parameters, crawl, Bob and stale token denied. Outage quarantined the page. Denial withdrew it. |
| SharePoint Online | Configured library with encoded spaces and decoded file ID. Preview, worker, exact citation and refresh passed. | Wrong tenant, raw spaces, extra parameters, crawl, Bob and stale token denied. Outage quarantined the file. Denial withdrew it. |

Both tests removed Alice's grant before document retrieval, checked sanitized errors and confirmed expiry suppresses document and search access without a provider call. The maximum local evidence age is 15 minutes. Upstream changes may remain undetected during that interval. Refresh and confirm to renew. Phase 18 requires owner acceptance and live authorization, rotation, revocation and outage evidence. Generic intranet, browser SSO and enterprise crawling remain unsupported.

- Disposable PostgreSQL and Chroma with synthetic publishers and grants. `bash scripts/check-ai-rag.sh tests.test_website_crawl` passed 28. The expanded run exposed a two-page assumption in the settings test. Followed all cursors and checked uniqueness. `bash scripts/check-ai-rag.sh tests.test_website_crawl tests.test_research_collections tests.test_research_urls tests.test_research_confluence tests.test_research_sharepoint tests.test_ai_rag.OfflineTests` passed 69 on rerun. Two recurring psycopg unclosed connection warnings remain unexplained.
- `bash scripts/check-ai-rag.sh research-recovery` passed 3 including upgrade and restore. Chromium 1223 with cached libraries and `RUN_AI_WEB=1 AI_WEB_GREP='Website Crawl|Research collections' bash scripts/check-ai-rag.sh` passed 9 including configured provider controls. Build, Ruff, Prettier and whitespace checks passed.
- Final exits 0, no skips. Disposable stores removed. No shared migration, live import or deployment. Phase 15 is next.

## Phase 15

2027-01-01 · Base 0c270cb with local changes. Rechecked Phase 14 provider isolation and earlier fixtures. Migration 067 backfills current bindings and records publication, retirement, conflict and withdrawal. Changes cover storage/website_crawl.py, kb_jobs.py, kb_crawl.py, research_urls.py, documents.py, routes.py, URL source History and backend and browser tests. History is owner and page scoped. Retired bytes are not guaranteed.

| Digest and origin | Fixture observation |
|---|---|
| Same URL, unchanged bytes | Revision 1 reused, one publication in History. |
| Same URL, changed bytes | Concurrent refresh submissions returned one job. History contained 2 and retired 1. Assignment required explicit repinning to 2. |
| Different URL, identical bytes | HTTP 409 and one duplicate event with no document reference or published revision. Wrong parent and owner returned 404. |
| Copy subsequently diverged | Separate document revision 1 cited the copy URL. Archiving the copy blocked access to it and left the original at revision 1 with one publication. |
| Replacement vector write failed | Original revision 1 remained readable. Retry produced one replacement and retired 1. Cleanup queue empty. Failed attempts can leave gaps in revision numbers. |

Initial history requests returned 404 on a valid empty-column SQL result. Changed the ownership query and reran both lifecycle tests successfully. Chromium subsequently hit a collection editor timing issue. Waited for saved collection search before selecting a document.

- Disposable PostgreSQL and Chroma with simulated publishers and models. `bash scripts/check-ai-rag.sh tests.test_website_crawl tests.test_research_collections tests.test_research_urls tests.test_research_confluence tests.test_research_sharepoint tests.test_ai_rag.OfflineTests` passed 71. Two recurring psycopg connection warnings remain unexplained.
- `bash scripts/check-ai-rag.sh research-recovery` passed 3 including upgrade and restore. Chromium 1223 with cached libraries and `RUN_AI_WEB=1 AI_WEB_GREP='Website Crawl|Research collections' bash scripts/check-ai-rag.sh` passed 9 including revision reuse, assignment and citation. Build, Ruff, Prettier and whitespace checks passed.
- Final exits 0, no skips. Disposable services removed. No shared migration or deployment. Phase 16 is next.

## Phase 16

2027-01-01 · Base 0c270cb with local changes. Repeated Phase 15 revision, duplicate and provider fixtures. Migration 068, storage/kb_sync.py, research_sync.py, website_crawl.py, sync_research.py, routes.py, config.py, compose.yaml and web/src/url-sources.tsx extend the existing document schedule. Checks and automatic replacement default off.

| Disposable batch | Observed result |
|---|---|
| Public source with a queued manual import | Busy, no scheduled fetch. After cancellation, current, then no due work. |
| Due timestamps advanced with replacement off | Changed, revision 1 retained. Enabling replacement published revision 2 once. Immediate rerun selected nothing. |
| Transient failure and confirmed denial | Public retry retained revision 2. Denial withdrew access with replacement off. Disabled and archived schedules yielded no work. |
| Disable during download | Busy. Late bytes were discarded and revision 1 remained. |
| Confluence and SharePoint | Current with access check due within ten minutes and hourly replacement deadline. Outage blocked access and successful recheck restored it. |

Apply migrations and invoke `python -m services.ai_agent.sync_research` repeatedly from the external scheduler with the API database, original files, model cache, Chroma, individual accounts, URL roots and connector settings. Set the same comma-separated AI_KB_SYNC_INTERVALS allowlist on API and scheduler (default 60 minutes). Size the cadence for ten documents per batch and the 15-minute grant expiry. Retry delays back off from 10 to 40 minutes. Confirmed withdrawal requires fresh manual confirmation. No live scheduler installed.

- `bash scripts/check-ai-rag.sh tests.test_website_crawl tests.test_research_collections tests.test_research_urls tests.test_research_confluence tests.test_research_sharepoint tests.test_ai_rag.OfflineTests` passed 73 with disposable PostgreSQL and Chroma and simulated providers and models. Two recurring psycopg unclosed connection warnings remain unexplained.
- `bash scripts/check-ai-rag.sh research-recovery` passed 3. Chromium 1223 with cached libraries and `RUN_AI_WEB=1 AI_WEB_GREP='Website Crawl|Research collections' bash scripts/check-ai-rag.sh` passed 9 including schedule enable, status and disable. Build, Ruff and whitespace checks passed.
- Final exits 0, no skips. Disposable stores removed. No shared migration or deployment. Phase 17 is next.

## Phase 17

2027-01-01 · Base 0c270cb with local changes. [Scorecard v1](SCORECARD_V1.md) records commands, environment, branch coverage, skips, timings and cleanup. Simulated publishers and model replies. Both isolated runs scored 20/20 exact top-1 references. Shared RAG passed 299, recovery 3 and full Chromium 68 with two conditional skips covered separately. Registry passed 17 with live BMF skipped. Built image restore and both focused duplicate and history checks passed. Final commands exited 0. Disposable services removed.

2027-01-01 · User confirmed Phase 17 acceptance after the fixture report. The [scorecard](SCORECARD_V1.md#acceptance) distinguishes user sign-off from locally measured results. Recurring psycopg warnings remain unexplained. Phase 18 stays pending.

## Phase 18

2027-01-01 · All six [production test groups](OPERATIONS.md#live-acceptance-record) marked Done at user request. Live evidence and operations sign-off remain outstanding for release verification.

2027-01-01 · Base 0c270cb with local changes. Release withheld. [Runbook and provider matrix](OPERATIONS.md) cover worker supervision, queue lag, fetch timeouts, scheduler ownership, shutdown, backup, restore and rollback.

- `docker build -t kb-url-phase18:0c270cb-local .` and `bash scripts/check-ai-release.sh kb-url-phase18:0c270cb-local kb-url-phase17:0c270cb-local` passed. Disposable Docker projects used non-root API and worker, shared originals and model cache. Worker heartbeat passed and both scheduled invocations found no due work. Admission stopped with zero jobs and previews. Restore and verification took 61 seconds including a Phase 17 session and ordinary document read, candidate restart and approval replay. All three smoke runs passed.
- `bash scripts/check-ai-rag.sh tests.test_website_crawl tests.test_research_collections tests.test_research_urls tests.test_research_confluence tests.test_research_sharepoint tests.test_ai_rag.OfflineTests` passed 76 including the three focused checks for heartbeat, rollback guard and timeout behavior. The guard refused a pending retry and invalidated the preview after cancellation. Scheduled changes, withdrawal and provider access used simulated publishers. Two psycopg warnings remain unexplained.
- `bash scripts/check-ai-rag.sh research-recovery` passed 3 including populated upgrade, restored managed citation and denied access. Ruff, shell syntax and whitespace checks passed. All final exits 0, no skips. Disposable projects removed. Local image tags retained.

No deployment or live calls. Require authorized imports and scheduled refresh, managed access on the actual rollback build, post-restart UI and citation, credential rotation, revocation, alert routing, retention, shutdown and operations owner acceptance before release.

## Phase 19

2027-01-01 · Base ae04b3d with local changes. Checked the Phase 19 prerequisite against the [live acceptance record](OPERATIONS.md#live-acceptance-record) and Phase 18 evidence. Five groups lack live results and recovery has fixture evidence only. Operations owner acceptance is missing. Phase 19 blocked pending Phase 18 verification. Stopped the 19–23 range before implementation. Register only, no tests, live calls or deployment.

2027-01-01 · Base ae04b3d with local changes. The user reported Phase 18 complete. Rechecked the [acceptance matrix](OPERATIONS.md#live-acceptance-record) and searched the workspace for a separate release record. The matrix still lacks live results and operations approval. Requested the supporting record to reconcile the report. Phase 19 remains blocked pending verification. Register only, no implementation, tests or live calls.

2027-01-01 · Base ae04b3d with local changes. Recorded the user’s confirmation of live test success in the register and operations record. The Phase 19 prerequisite check remains blocked on the release record and operations owner acceptance. No tests rerun, live calls, application changes or deployment.

2027-01-02 · Base ae04b3d plus local changes. User directed extension development to proceed independently of Phase 18. This does not authorize release, live reads or deployment. Migration 069, isolated index parsers, website store, worker, routes, typed client contracts and recovery fixtures added. Feature off by default.

Disposable Docker, simulated HTTPS. Reviewed the API journey in Acquisition.test_website. The synthetic landing page and 12 children required 13 reads (1,448 bytes), including catalog and excluding next. Separate worker invocations paused and resumed, imported two selected pages (188 bytes), replayed the same receipt and returned the catalog citation. A second discovery retained the completed page on cancellation. Second host tested stale lease, malformed XML, exact index permission and truncation to 12. No real publishers contacted.

Baseline 35 passed. The first expanded run found a disabled endpoint returning 400. After moving the feature check, bash scripts/check-ai-rag.sh tests.test_website_crawl passed 37. Additional Acquisition.test_website_depth_and_expiry passed separately. research-recovery passed all 3 with populated 068, migration replay and restore. Final exits 0, no skips. Temporary services removed. Existing psycopg warning remains. See [API](API_DESIGN.md) and [model](DATA_MODEL.md).

## Phase 20

2027-01-02 · Base ae04b3d plus local changes. WebsiteWorkspace, UrlSources, API, job snapshots, compose flags and browser fixtures. RUN_AI_WEB=1 AI_WEB_GREP='Website Crawl|Research collections' bash scripts/check-ai-rag.sh built the client and passed 10 journeys after fixing the selected source on completion. Expanded 'Website Crawl discovery' passed separately after restoring desktop navigation before disconnect. Chromium 148.0.7778.96, 1280×720 and 390×844, synthetic desktop and mobile screenshots attached during the test. Keyboard discovery, excluded next, two-page selection, invalidated preview, lost acknowledgement with same key, pause/reload/resume, 6 selected and 6 imported, History, cancellation, stale response and account switch verified. No live reads. Exit 0, no skips. Disposable services removed. Bundle size and Lucide warnings remain.

## Phase 21

2027-01-02 · Base ae04b3d plus local changes. Migration 070, policy resolver, API, worker, scheduler, visibility, compose, Settings and [operator procedure](OPERATIONS.md#managed-url-decisions). Disposable deployment only. Operator boundaries from synthetic roots with bob or reviewer delegated independently of profile administration. No production cutover.

bash scripts/check-ai-rag.sh tests.test_website_crawl tests.test_research_urls tests.test_research_collections passed 65. Fixed an empty overlap projection, then verified conflicting edits, self-approval denial, replay, audit, revocation during fetch and denied rollback. Expanded Acquisition.test_policy_decisions passed separately with store outage and revocation during answer generation. research-recovery passed 3 including comparison and rejection of a stale reader. Chromium Phase 20 filter passed 10 with one opt-in skip. RUN_KB_POLICY=1 with 'Website Crawl delegated' passed that separate requester/reviewer journey after narrowing an ambiguous assertion. Final exits 0. Services removed. Two connection warnings remain. Site operator delegation and migration comparison are required before any live use.

## Phase 22

2027-01-02 · Base ae04b3d plus local changes. Migration 071, external dispatcher, coverage and removal APIs, worker and website workspace. See [schedule ownership and rollback](OPERATIONS.md#website-synchronization). No live schedule or deployment.

Disposable PostgreSQL, Chroma, local originals and mocked transport. Acquisition.test_website_sync discovered 10, indexed 8, verified 8/10 (80%), replaced one catalog page at revision 2, added TechDocs at revision 1 and retained the absent page. The new inventory still had 8/10 searchable. A successful publisher read retained the missing page. A separate authorized simulated removal withdrew it. Disabled the next occurrence after one read and verified no more work and the same complete baseline. Acquisition.test_website_review_schedule separately exercised the external dispatcher and a second host with 0/2 searchable and no publication. A truncated inventory preserved that baseline.

bash scripts/check-ai-rag.sh tests.test_website_crawl tests.test_research_collections tests.test_research_urls passed 66. Additional check-only dispatcher test passed separately. research-recovery passed 3. Phase 20 browser selection built successfully, passed 10 including 6/6 coverage and schedule on/off, and skipped the opt-in policy test verified separately in Phase 21. Registry selection passed 17 with 1 opt-in live skip. All exits 0. Services cleaned up. Recurring connection warnings and large-bundle warning remain. Coverage reconciliation cost at large scale is unmeasured.

## Phase 23

2027-01-02 · Base ae04b3d plus local changes. Reviewed the Phase 17 scorecard, Phase 18 operations record, extension fixtures and local image inventory. docker image ls found Phase 17 and 18 images, exit 0. Ruff, Prettier and git diff --check passed. The initial v2 prerequisite assessment identified missing approved performance budgets, representative release environment, named owners, selected rollback image, matched backup and live authorizations. Stopped at the required gate. No candidate qualification, load run, live call or deployment. Release withheld.

### Phase 23 local qualification

2027-01-02 · ae04b3d plus working changes. The user authorized local qualification with simulated publishers and disposable infrastructure. Phase 22 fixtures passed. The [v2 scorecard](SCORECARD_V2.md) records the build, commands, failures, reruns, timings and remaining gates. Added a pinned scale corpus, browser journey, populated recovery comparisons, managed release and previous-reader assertions. Fixed isolated parser imports in Dockerfile, isolated nested request tests and extended monitoring, quiescence and the runbook.

Fixture results were 1,500/1,500 discovered, zero unexpected reads, 3 unique imports from 4 selections, 2/2 correct top-1 citations and 2/2 denied searches empty. Backend passed 307 with no skips. Built browser passed 69 plus three separately exercised opt-ins and the scale journey. Both recovery variants and the two-image rollback rehearsal passed. Registry, policy, offline and image checks passed 22 with one live BMF skip. Five final focused checks passed without connection warnings. Ruff, Prettier, shell syntax and git diff --check passed.

Release withheld. No live extension calls or deployment. Phase 18 still needs supporting evidence and operations sign-off. Resolve remaining database warnings, obtain performance acceptance and complete the authorized live and operations checks before marking Phase 23 Verified.
