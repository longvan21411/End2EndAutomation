# Research Expert Agent implementation register

Independent Research Agent numbering follows the revised roadmap with assignment and isolation before external ingestion. Phase 01 is an audit. Later rows describe planned work and the capabilities available for reuse.

| Phase | Scope | Status | Baseline and next decision |
|---|---|---|---|
| 01 | Existing implementation audit | Verified | [Audit and reproduction steps](AUDIT.md). Local installation remains behind checkout. |
| 02 | Centralized knowledge management | Verified | [Evidence](#phase-02) |
| 03 | Collections and categories | Verified | [Evidence](#phase-03) |
| 04 | User Agent selection and assignments | Verified | [Evidence](#phase-04) |
| 05 | Permissions and isolation | Verified | [Evidence](#phase-05) |
| 06 | Document processing | Verified | [Evidence](#phase-06) |
| 07 | URL ingestion | Verified | [Evidence and configuration](#phase-07) |
| 08 | Website discovery | Verified | [Evidence and limits](#phase-08) |
| 09 | Confluence | Fixture verified | [Configuration and live verification gate](#phase-09) |
| 10 | SharePoint | Fixture verified | [Configuration and live verification gate](#phase-10) |
| 11 | Versioning and duplicates | Verified | [Import decisions and cleanup](#phase-11) |
| 12 | Synchronization | Fixture verified | [Worker and deployment requirements](#phase-12) |
| 13 | Search | Verified | [Collection search and ranking](#phase-13) |
| 14 | Multi-source synthesis | Verified | [Extractive synthesis and attribution](#phase-14) |
| 15 | Freshness and conflicts | Verified | [Review eligibility and conflict checks](#phase-15) |
| 16 | Research playground | Verified | [Draft collection diagnostics](#phase-16) |
| 17 | Monitoring | Verified | [Collection, indexing and sync health](#phase-17) |
| 18 | Planner and Reviewer | Verified | [Collection routing and evidence checks](#phase-18) |
| 19 | Evaluation | Fixture verified | [Paired evaluation](#phase-19) |
| 20 | Production readiness | Release blocked | [Recovery evidence and release checks](#phase-20) |

## Phase 02 handoff

Keep existing profile document IDs and retrieval behavior intact when no collection is configured. Use [existing storage](../../../services/ai_agent/storage/documents.py) for content and preserve the separate project review process. Verify that a second account cannot enumerate another owner's collection, editing cannot overwrite a concurrent change, and archiving leaves shared originals and existing profile references intact. Do not use the running schema 017 installation for development migrations.

## Phase 02

2027-01-01 · Migration 056 adds private collections. Research → Knowledge Base supports create, list, edit, archive and restore. The focused check-ai-rag.sh tests.test_research_collections fixture passed the lifecycle test, covering ownership, stale updates, normalized duplicate names and pagination. TypeScript and Ruff passed. No changes to shared storage.

## Phase 03

2027-01-01 · Migration 057 adds category and revision-pinned document membership. Updating replaces the selected members atomically, independent of file storage. Both focused tests passed on disposable PostgreSQL and Chroma, including foreign, duplicate and stale pins and removal without deletion. TypeScript and Ruff passed.

## Phase 04

2027-01-01 · Migration 058 adds multiple version-bound User Agent links per private collection and a session corpus fingerprint. The Research panel lists eligible targets and their source skills. Three focused tests passed including CFW and FLeaT assignment, restricted catalog visibility and unassignment. TypeScript and Ruff passed. Assigning links requires admin access and does not grant other accounts access.

## Phase 05

2027-01-01 · All seven existing tests passed with `bash scripts/check-ai-rag.sh tests.test_research_collections` on disposable PostgreSQL and Chroma. Verified account isolation, independent CFW and FLeaT access, admin loss, deployment overrides, reindexing, blocked stale chat and history, and revocation during generation.

## Phase 06

2027-01-01 · Personal documents now accept DOCX, XLSX and JSON using the existing isolated parser. Previews and citations preserve paragraph and page segment, sheet and range, or JSON pointer. Spreadsheet formulas and unreadable cells are skipped. Files with no usable text or more than 2,000 chunks are rejected. PDF, Markdown and TXT keep their existing parsing behavior.

Research → Knowledge Base processes up to five distinct filenames totaling 20 MiB per selection. Each upload succeeds or fails independently through the single-file API. Changed files with the same name replace the indexed revision. Select the new revision and save to update collection membership. Project review remains separate.

Passed 24 Python checks via `bash scripts/check-ai-rag.sh tests.test_research_collections tests.test_ai_rag.OfflineTests tests.test_ai_rag.Integration.test_upload tests.test_requirement_sources`. Four Chromium checks passed with `RUN_AI_WEB=1 AI_WEB_GREP='Research collections|assign, preview and reopen|document, cited answer' bash scripts/check-ai-rag.sh` using local Chromium and runtime libraries. Ruff and the TypeScript production build passed. No new migration or shared installation changes.

## Phase 07

2027-01-01 · Migration 059 adds one pending preview per account. URL imports are disabled by default. Set `AI_RESEARCH_URL_ROOTS` to comma-separated approved public HTTPS directories with lowercase hostnames and trailing slashes, for example `https://docs.example.org/manual/`. Every individual account can import from these roots. Removing a root blocks new fetches and confirmation. Existing private snapshots remain indexed until deleted.

Research → Knowledge Base → Import from URL accepts one static HTML page or supported document up to 2 MiB. Each fetch has a 12-second worker timeout. Redirects, credentials, queries, fragments, encoded paths, nonpublic addresses and nonstandard ports are rejected. No links are followed. Preview shows an excerpt and any existing revision. Confirmation within ten minutes checks the current policy, fetches again and compares the content digest and local revision. A newer preview replaces the previous one.

Imported documents use the URL as their source. Identical content reuses the owner's existing document and citation. Reindex reads the saved original. To refresh, preview and import again, then select the new revision in the collection. Official publication and project review stay separate.

Passed 29 tests with `bash scripts/check-ai-rag.sh tests.test_research_collections tests.test_ai_rag.OfflineTests tests.test_ai_rag.Integration.test_upload tests.test_requirement_sources tests.test_research_urls` and four Chromium journeys with the Phase 06 browser selection. Ruff, Prettier and the production build passed. Tests used simulated publisher responses, disposable PostgreSQL and Chroma. Live publisher connectivity and deployment remain unverified.

## Phase 08

2027-01-01 · Research → Knowledge Base → Discover links calls `POST /research/urls/discover` for one approved static HTML page. The worker uses the Phase 07 fetch limits and rejects redirects. The isolated parser collects up to 256 anchor references of at most 1,024 characters each. Discovery returns at most 50 distinct supported links inside the most specific approved directory matching the page. Relative paths resolve against the page URL. Fragments, duplicates and links to the starting page are removed.

Discovery stores nothing and never fetches child pages. Select a result for Phase 07 preview and confirmation. The list remains available for further selections. No new migration or configuration is required.

The Phase 07 verification commands passed 31 Python checks and four Chromium journeys with simulated publisher responses and disposable databases. Covered single-page fetching, link filtering and limits, selection, preview, import and collection assignment. Ruff, Prettier and the production build passed.

## Phase 09

2027-01-01 · Research → Knowledge Base accepts one Confluence Cloud page ID. The connector is disabled by default. Configure the approved HTTPS origin in `AI_CONFLUENCE_SITE` without a trailing slash, its UUID in `AI_CONFLUENCE_CLOUD_ID`, and comma-separated numeric space IDs in `AI_CONFLUENCE_SPACES`. Inject `AI_CONFLUENCE_TOKENS` through server secrets as a JSON mapping of exact application subjects to their individual delegated OAuth access tokens. Verify each mapping and rotate tokens externally. Shared token values are rejected.

Preview and import request the current page independently. Site, space, page identity, content and version must match. The connector reuses migration 059 and the ten-minute owner preview slot. Imports persist private snapshots. Revoking remote access blocks future imports but does not withdraw stored copies. Reconciliation belongs to Phase 12.

36 Python checks passed with the Phase 07 command plus `tests.test_research_confluence`. Four Chromium journeys, production build, Ruff and Prettier passed. Simulated responses covered grant denial, revoked permissions, wrong site, space or page, changed versions, redirects, preview replay and private document access. Before deployment, confirm tenant approval, application permissions, response fields and page restrictions against the intended live site.

## Phase 10

2027-01-01 · Research → Knowledge Base supports private snapshots from one approved SharePoint Online library. Set `AI_SHAREPOINT_LIBRARY` to the library URL, for example `https://example.sharepoint.com/sites/demo/Shared Documents`. Inject `AI_SHAREPOINT_TOKENS` as server-only JSON mapping individual application subjects to distinct delegated SharePoint access tokens. Verify identity mappings and rotate tokens externally. The connector defaults to disabled.

Enter a relative file path such as `Team/My Guide.txt` using literal spaces. The six Phase 06 formats are supported up to 2 MiB. Preview and confirmation each read the file through SharePoint REST. Redirects, changed content, expired previews and changed local revisions block import. Migration 059 supplies the shared preview slot. Previously imported snapshots remain available after remote revocation until locally removed. Reconciliation is planned for Phase 12.

41 Python checks passed with the Phase 07 command plus `tests.test_research_confluence tests.test_research_sharepoint`. Four Chromium journeys, production build, Ruff and Prettier passed. Simulated responses covered account isolation, library boundaries, redirected and incomplete downloads, permission loss, changed content and replay. Before deployment, verify tenant consent, token audience, allowed and denied files, and access revocation on the intended live site.

## Phase 11

2027-01-01 · URL, Confluence and SharePoint previews distinguish new, unchanged, replacement and duplicate content. Identical bytes in the same account reuse the existing document and citation. When a different source matches, the previous source remains unchanged. Confirmation rechecks the match and revision under the owner document lock. A changed match or a preview from before this update requires a fresh preview.

Replacement uses the existing revision cleanup queue. Superseded originals are removed and collection pins require reselection. No migration or historical archive was added.

42 Python checks passed with the Phase 10 selection. Tests covered owner isolation, reuse across URLs, stale duplicate rejection and removal of the superseded original. Four Chromium journeys passed including unchanged document reuse. Ruff, Prettier, production build and diff checks passed. Remote responses were simulated.

## Phase 12

Migration 060 registers imported HTTPS documents. Review inferred providers for older imports before enabling the worker. Configure an external scheduler to invoke `python -m services.ai_agent.sync_research` every five minutes using the application configuration, database, vector service and originals volume. Each invocation processes at most ten due documents. Increase frequency for larger backlogs. No scheduler is installed automatically.

Access checks run hourly when the worker is active. Automatic content replacement is opt-in per document under Research → Knowledge Base. Changing the setting queues a check. Replacement requires reselecting collection pins. A duplicate keeps the existing revision. Workers recheck the schedule and revision under the document lock before writing.

Confirmed denial, missing remote documents, removed accounts and explicitly removed delegated grants withdraw the snapshot using document deletion and revision cleanup. This can delete originals. Incomplete connector settings, network failures and delegated HTTP 401 responses retain the snapshot and retry after ten minutes. Investigate repeated retries and renew credentials externally. Use `python -m services.ai_agent.reconcile_documents` for interrupted cleanup. Access changes are detected only when the worker runs.

The Phase 10 selection passed 44 Python checks and four Chromium journeys with disposable storage and simulated remote responses. Covered opt-in replacement, owner checks, stale revisions, retry, withdrawal and schedule persistence. Live scheduling and tenant access remain unverified.

## Phase 13

Select an active saved collection under Research → Knowledge Base. POST `/research/collections/{id}/search` accepts the saved revision, query and optional top_k (1–20, default 4). Search checks owner, repository access and current document pins before returning cited excerpts. Unsaved edits are excluded.

Exact phrases take priority. Reciprocal rank fusion combines keyword overlap and up to 20 semantic candidates. Project term expansion stays within project policy. Search warns when keyword scanning reaches its 5,000-chunk limit or semantic retrieval is unavailable. Keyword-only hits have null distance.

41 Python tests and four Chromium journeys passed with disposable storage. Checks included identifier priority, semantic fallback, stale revisions, owner isolation, archiving and cited results. Ruff, Prettier and the production build passed.

## Phase 14

Under Research → Knowledge Base, select a saved collection and include one to four others. POST `/research/synthesis` takes a query, two to five distinct collection IDs with revisions in `collections`, and optional `top_k` (5–20, default 8).

The combined search shares Phase 13's candidate limits. Each collection with matches gets representation before additional documents and passages. A shared passage lists all selected collections containing it. The extractive summary groups identical sentences and links to numbered excerpts with document and collection revisions. It warns about missing coverage or a single matching document. It does not assess freshness or resolve conflicts.

42 Python tests and four Chromium journeys passed with disposable storage, including shared sources, repeated findings, owner checks, stale and archived collections, and two-collection attribution in the UI. Ruff, Prettier and the production build passed.

## Phase 15

Collection search and synthesis check the latest review per project before and after retrieval. An accessible pinned document with review history needs at least one unexpired, unwithdrawn review matching its revision and content digest. Results show the latest eligible expiry without project names. Documents without review history remain searchable with unknown freshness. Review expiry does not establish when remote content last changed.

Synthesis flags possible conflicts between distinct documents and links to the numbered excerpts. Rules compare explicit values for the same subject and predicate, or opposite requirements such as “must” and “must not”. They only inspect selected findings, can miss paraphrases or flag compatible statements, and leave resolution to the reader.

44 Python tests and four Chromium journeys passed with disposable storage. Coverage included expiry, reapproval, withdrawal during retrieval, comparison links and access isolation. Ruff, Prettier and the production build passed.

## Phase 16

In the User Agent draft Playground, enable a research skill and choose a saved collection under Test collection. The optional `collection` field on POST `/agents/playground` accepts a collection ID and revision. This limits document retrieval to that collection for one test and leaves published settings and assignments unchanged.

Results show the collection revision, eligible and matched document counts, exclusions by review and draft scope, and retrieved excerpts. Counts start with accessible, current, ready members. The server rechecks the collection and eligible pins during retrieval and before returning diagnostics. Reviewed project agents and Git commands cannot use this override.

47 Python checks and five Chromium journeys passed with disposable storage, including stale and archived collections, draft isolation, cited excerpts and saved-profile regression coverage. Ruff, Prettier and the production build passed. The Python suite emitted warnings about unclosed psycopg connections.

## Phase 17

Research Agent → History loads GET `/research/monitoring` on open and manual refresh. Collection counts cover the signed-in user's active and archived collections. Active collections with no accessible ready revision and individual outdated or unready pins are counted separately. Index totals cover personal knowledge documents, with chunks and recorded embedding tokens counted once per ready document. Missing usage is flagged separately.

Sync totals include personal imports outside collections. Due checks can overlap with retry, changed or duplicate outcomes. Last and next check times reflect stored jobs. They cannot confirm that the external scheduler is running.

48 Python tests and five Chromium journeys passed with disposable storage, covering isolation, reindexing, archiving, scheduling, retry, withdrawal and panel refresh. Ruff, Prettier and the production build passed. Python emitted warnings about unclosed psycopg connections.

## Phase 18

For a User Agent with document retrieval enabled, start a question with `/research` or mention “my collections” or “assigned collections” to search only the agent's accessible collection pins. Singular forms also work. Missing matches yield an insufficient evidence response. General Assistant and explicit Git commands retain their existing routing.

Assignment resolution uses Phase 15 review eligibility. The workflow rechecks collection access at review and response time. The Reviewer verifies collection citations against the pinned revision, source and chunk location. Team research still requires the excerpt digest.

50 Python regression tests, 11 routing and tool tests, five Chromium journeys, Ruff and the production build passed. Coverage included collection-only retrieval, missing assignments, revocation during generation and incorrect citation sources. Python emitted warnings about unclosed psycopg connections.

## Phase 19

Run `bash scripts/check-ai-rag.sh tests.test_research_collections`. The versioned comparison uses fixed synthetic labels for SYS-42 and SYS-420, a competing unselected source, a second account and a stale revision. Each mode must pass three access checks, rank both identifiers first and ground both findings in the labeled excerpts and document revisions. Keyword mode simulates a semantic timeout without waiting for a network timeout.

All 17 tests passed. Keyword and hybrid both scored 3/3, 2/2 and 2/2 respectively. Median and maximum successful request times across two searches and one synthesis were 39.9 and 40.4 ms for keyword, 114.5 and 126.2 ms for hybrid. These are local observations. Independent review of representative target cases and latency acceptance remain open.

## Phase 20

2027-01-01 · **Hold release.** A read-only local check found 17 migrations through 017 and no Research sync table. No shared data was migrated. The production target and approval records have not been supplied.

Run `bash scripts/check-ai-rag.sh research-recovery` with local Docker and the cached embedding model. The disposable 017 fixture preserved a managed profile through two migration passes to 060. A separate project restored the PostgreSQL dump, cold Chroma volume and original files. Checks passed for all migration names, assignment persistence, owner isolation, vector-backed search, sync preference, reindexing and rejection of the old document pin. The 51-test regression selection passed with simulated remote services and existing psycopg connection warnings.

### Release checklist

1. Record the target, candidate image digest, schema inventory, effective profile overrides, storage versions and owners. Compare migration filenames against the checkout. Stop on missing, unexpected or incompatible history. Run `bash scripts/check-ai-release.sh IMAGE_TAG` on the candidate and repeat the upgrade on an authorized isolated target copy.
2. Obtain security review of repository readers, administrators, URL roots, delegated tenant grants, private snapshot retention, deletion and log access. Verify allowed and denied imports and access revocation with designated tenant accounts.
3. Have independent reviewers approve the evaluation cases and latency budget. Record the result, rollback owner, maintenance window, backup references and recovery targets in the release ticket.
4. Pause writers and sync jobs before capturing matching database, vector and originals backups. Verify restoration in isolation. With change approval, apply migrations and repeat owner, restricted-reader, search and reindex checks before reopening writes.
5. Verify worker scheduling, last successful checks, retry handling and alerts with operations. Record operational sign-off before enabling production traffic. If checks fail, keep writers paused and restore the prior image and all three matching backups. Recheck access and citations before resuming.
