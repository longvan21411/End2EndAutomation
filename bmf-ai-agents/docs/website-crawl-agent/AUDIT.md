# Preliminary architecture inventory

Static inspection at `0c270cb` for planning only. Phase 01 remains open. No runtime, deployment or service connectivity was verified. Paths below are relative to [services/ai_agent](../../../services/ai_agent/) unless prefixed by web or tests.

| Existing evidence | Reuse and gap to investigate |
|---|---|
| [System map](../../../services/ai_agent/agents/skills.py), agents/registry.py, agents/system/research.py | SYSTEM reserves role IDs. Research exposes retrieval skills. Check collisions with stored profiles named website_crawl before reserving it. Ensure management operations cannot become planner actions. |
| [Routes](../../../services/ai_agent/routes.py), web/src/research-collections.tsx and web/src/agents.tsx | Research already accepts a specific URL from the UI. Reuse preview, import, discovery and collection controls. Add a durable source list and System Agent entry. |
| storage/research_urls.py, rag/url_fetch.py, config.py, compose.yaml at root | AI_RESEARCH_URL_ROOTS approves HTTPS directories. Empty disables public import. Worker checks DNS, TLS and content type, limits input to 2 MiB and refuses redirects. Discovery lists candidates only. Confirm actual runtime policy without printing values. |
| storage/migrations/056 through 060, storage/research.py | Private collections, revision pins, profile configuration bindings, one pending preview per owner and document schedules exist. Multiple saved sources need independent settings even when a preview is replaced. |
| storage/research_urls.py import_plan and commit_preview, storage/documents.py index | Preview binds duplicate identity and bytes for ten minutes. Owner-wide digest reuse may return a document with a different source. Test provenance and revocation before permitting alias reuse. |
| rag/ingest.py, rag/embeddings.py, rag/retrieve.py, reconcile_documents.py | Inspect original files, vector cleanup and failed replacement behavior. Reuse the document lifecycle instead of maintaining a second vector index. |
| storage/confluence.py, storage/sharepoint.py, storage/research_sync.py, sync_research.py | Subject-specific connectors and an externally triggered worker exist. Check withdrawal, which can remove documents, and stale pins after replacement. Avoid competing schedules. |

The [Research register](../research-agent/IMPLEMENTATION_STATUS.md) reports fixture coverage for enterprise connectors and synchronization. Its results cannot establish Website Crawl readiness. Compare [agent groups](../AGENT_GROUPS.md) and [CFW procedures](../cfw-agent/MASTER_PROMPT.md) for permission and evidence conventions.

## Phase 01 evidence to collect

Record revision, environment, trace from browser to storage and back, representative tests and skips. For each row classify reuse, extension or gap with file and symbol, responsible phase and risk. Inventory schema head, role collisions, existing source duplicates, configuration availability and restore dependencies using authorized metadata only. Reconcile observed differences with this plan. Link results from the register.

## Technical review against 0c270cb

This is a design review. The following gaps require implementation evidence before their gates can pass.

| Priority | Observation and consequence | Required response |
|---|---|---|
| High | [TeamTests.test_contracts](../../../tests/test_ai_team.py) equates SYSTEM with workflow STEPS. agents/skills.py generates grantable entries from module.SKILLS and storage/management.py publishes project_skills. | 02 must distinguish management-only roles explicitly and test both sets. No artificial chat step. |
| High | [commit_preview](../../../services/ai_agent/storage/research_urls.py) indexes directly. Migration 059 keys previews by owner, with no operation purpose. Legacy confirmation could bypass source checks. | 07 must bind purpose and enforce it in every consumer before any side effect. |
| High | [Migration 002](../../../services/ai_agent/storage/migrations/002_documents.sql) enforces owner/source and active owner/hash uniqueness. [Research assignment resolution](../../../services/ai_agent/storage/research.py) carries document IDs and revisions only. | 03, 07 and 15 must reject ambiguous duplicates. Do not create a second row for the same active owner/hash or infer a URL from a digest. |
| High | [documents.index](../../../services/ai_agent/storage/documents.py) can enroll imports in sync. [research_sync.check](../../../services/ai_agent/storage/research_sync.py) can remove a document on withdrawal even when replacement is off. | 07 must protect existing references and coordinate sync before first index. 16 adds user schedules. |
| High | routes.collection_targets and collection_pins depend on agent_admin. [retrieve.visible](../../../services/ai_agent/rag/retrieve.py) does not compare source for ordinary citations. | 11–12 must test rendered URLs, history and grant loss separately from vector matching. |
| High | [Database connections](../../../services/ai_agent/storage/database.py) use autocommit. [chat.lock](../../../services/ai_agent/storage/chat.py) is connection-scoped. | 09–10 need explicit short transactions, connection cleanup and recovery after a crash between document activation and job completion. |
| Medium | [Research UI](../../../web/src/research-collections.tsx) already submits url, page_id or path. [PageText](../../../services/ai_agent/rag/requirement_parser.py) collapses whitespace. PageLinks collects candidates only. | 05 reuses controls, 08 adds structure preservation, 13 bounds traversal and 14 translates approved provider URLs. |
| Medium | [RAG runner](../../../scripts/check-ai-rag.sh) dispatches by first argument. Recovery has a dedicated mode. | Use corrected [commands](EVALUATION.md) and verify actual executed test names. |

Focused baseline during review ran `.venv/bin/python -m unittest tests.test_ai_team.TeamTests.test_contracts tests.test_ai_team.TeamTests.test_profile_configuration tests.test_research_urls.Policy` with five passes. These checks cover existing contracts and simulated transport policy only. No migration, browser, worker or live publisher result is implied.

The expanded Registry selection in [evaluation](EVALUATION.md) ran 18 tests with 17 passes and one opt-in live BMF skip. The application logged unavailable database tracing during the isolated tests. This run does not establish database health or satisfy the Phase 01 fixture gate.

## Phase 01 baseline at 0c270cb

2027-01-01. Inspected the original checkout with pre-existing AGENTS.md edits and the untracked Website Crawl package. Used disposable accounts, generated database credentials, temporary originals and the test runner's isolated PostgreSQL and Chroma volumes. No deployed profile or private publisher was queried.

| Trace and observed evidence | Decision and responsible phase |
|---|---|
| SYSTEM has 15 workflow roles. TeamTests.test_contracts passes. No website_crawl role or profile in checked-in services or fixtures. Both UI headings append Agent. | 02 reserves the ID, partitions management from workflow, excludes grants and uses Website Crawl as module name. Check deployment-defined collisions before rollout. |
| Migrations 002 and 056–060 establish owner/hash uniqueness, pinned membership, assignment versions, owner-keyed preview and per-document schedule. Head 060 at audit. | 03 adds private source/page state without modifying original keys. 15 retains a conflict for different origins. |
| system-detail.tsx opens ResearchCollections. Public preview sends url, wiki sends page_id, library sends path. Confirmation carries preview_id only. | 04–05 add independent configuration CRUD and UI. 14 translates enterprise addresses only within connector scope. |
| owned resolves the account. approved_root and PublicHTTPS limit destination and transport. URL tests include rejected addresses, oversize responses, discovery and scope. | 06 validates before save without connecting. 07 must separate preview purposes before either confirmation path can index. 13 controls traversal. |
| stage splits for preview. commit_preview refetches and rechecks duplicate, checksum and revision. documents.index writes originals, chunks and vectors. URL lifecycle fixture checks the search citation source against the supplied URL. | 08 preserves page structure, 09 verifies all stores, 10 handles job interruption. Existing recovery fixture exercises upgrade, repeat migration and restore. |
| Documents list, detail, preview, reindex and search, Research search and synthesis, Playground, assigned profile pins, direct profile references and chat history use document identity. resolve and visible apply separate filters. | 07 gates publication across all readers. 11 verifies citation identity and 12 retains admin assignment rules. Test project and general scopes separately. |
| Provider imports upsert ai_research_sync. Due checks may withdraw documents with auto_update off. Manual reindex reads saved bytes. | 07 prevents unintended enrollment or deletion. 16 extends the same worker. 17 repeats regression and 18 verifies live scheduling. |

The selected RAG invocation starts with tests.test_research_collections, enabling named suites. Separate research-recovery mode runs legacy, seed and restore. Browser mode supplies a simulated publisher. This matches the Research register's fixture scope. The observed role count, pending preview and active digest constraints must be preserved or explicitly migrated.
