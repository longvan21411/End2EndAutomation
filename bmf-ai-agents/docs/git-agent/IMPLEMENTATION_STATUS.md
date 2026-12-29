# Git Agent Expert implementation status

**16 of 17 phases verified.** This register tracks the [Git Agent Expert plan](IMPLEMENTATION_PLAN.md) only. The baseline predates this roadmap. See the register for changes and test evidence.

## Existing baseline

- [Git version 1](../../../services/ai_agent/agents/system/git.py) registers role `git` and skill `git_review`. The [domain dispatcher](../../../services/ai_agent/agents/domains.py) routes eligible keyword matches and analyzes supplied output and authorized evidence. There is no live Git provider or repository mutation on this path.
- Existing [User Agent configuration](../AGENT_GROUPS.md#read-only-domain-assistance) controls grants. New General Assistant conversations can use the specialist. Earlier pinned profiles retain their policy. Project profiles require explicit grants.
- Existing [domain tests](../../../tests/test_ai_domains.py), workflow monitoring, document indexing and User Agent Playground are starting points. They do not establish Git-specific dashboard, live access, indexing, approval or benchmark coverage.

## Phase register

Use Pending, In progress, Blocked or Verified. Update the total above and record the date, changed behavior, commands, results, skips and remaining issues in the evidence column or a linked note. Reopen affected rows if a regression invalidates earlier evidence.

| Phase | Status | Verification evidence or blocker |
|---|---|---|
| [01 · Architecture, contracts and skill registry](phases/01.md) | Verified | [Verification](#phase-01-verification) |
| [02 · Git Agent dashboard and skill configuration](phases/02.md) | Verified | [Verification](#phase-02-verification) |
| [03 · Git knowledge management and document indexing](phases/03.md) | Verified | [Verification](#phase-03-verification) |
| [04 · Repository connections, authentication and permissions](phases/04.md) | Verified | [Verification](#phase-04-verification) |
| [05 · Read-only browsing and file retrieval](phases/05.md) | Verified | [Verification](#phase-05-verification) |
| [06 · Branch, commit, tag and history analysis](phases/06.md) | Verified | [Verification](#phase-06-verification) |
| [07 · Source parsing and intelligent indexing](phases/07.md) | Verified | [Verification](#phase-07-verification) |
| [08 · Hybrid code search and evidence-based answers](phases/08.md) | Verified | [Verification](#phase-08-verification) |
| [09 · Branch comparison and diff analysis](phases/09.md) | Verified | [Verification](#phase-09-verification) |
| [10 · Pull request analysis and automated review](phases/10.md) | Verified | [Verification](#phase-10-verification) |
| [11 · Dependency analysis and change impact](phases/11.md) | Verified | [Verification](#phase-11-verification) |
| [12 · Automatic synchronization and freshness](phases/12.md) | Verified | [Verification](#phase-12-verification) |
| [13 · Project memory and approved learning](phases/13.md) | Verified | [Verification](#phase-13-verification) |
| [14 · Git Playground and automated evaluation](phases/14.md) | Verified | [Verification](#phase-14-verification) |
| [15 · Monitoring and dashboard integration](phases/15.md) | Verified | [Verification](#phase-15-verification) |
| [16 · Human-approved Git write operations](phases/16.md) | Verified | [Verification](#phase-16-verification) |
| [17 · Security, regression and release documentation](phases/17.md) | Blocked | [Release checks](RELEASE.md) implemented. Three runtime image scans failed G2. No production sign-off. |

Find the first unverified row for [Continue Git Agent implementation](MASTER_PROMPT.md). See the Phase 14 component scores and Phase 16 approval checks below.

## Phase 01 verification

2026-12-28 · [Shared skill dispatch](ARCHITECTURE.md#phase-01-implementation), opt-in grants, typed review contracts, deadlines and deterministic read aggregation. No schema migration or additional Git access. Historical profile hashes remain unchanged.

- `.venv/bin/python -m unittest tests.test_ai_domains.SkillDispatch tests.test_ai_domains.Routing tests.test_ai_team.TeamTests` passed 11 tests covering grants, contracts, timeouts, partial results, routing and team compatibility.
- `RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh` passed 39 tests, including PostgreSQL session replay, Git timeout recovery, single-call usage, scheduled execution and the local MCP catalog.
- `bash scripts/check-ai-rag.sh` passed 31 checks across four groups, including ChromaDB, MiniLM, Git citations and denial of another account's project evidence.
- Ruff lint and formatting, Markdown links and whitespace checks passed. Additional `tests.test_ai_agent` coverage passed nine tests and skipped the optional live BMF test. Integration tests used a test BMF client. No live provider inference was performed.

## Phase 02 verification

2026-12-28 · [System Agent details](../AGENT_GROUPS.md#inspect-a-system-agent), per-profile permissions, editor, version history and links to activity, logs and role token reports.

- `RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh` passed 40 tests including effective permissions, authorized Git execution, revocation, stale edits, restoration and non-admin denial.
- `RUN_AI_WEB=1 bash scripts/check-ai-rag.sh` with local Chromium passed all 32 browser tests after fixing an import and waiting for sign-out before reconnecting. Verified keyboard entry, 375 px layout, profile save, reload, removal, API recovery and account switching.
- Ruff and whitespace checks passed. No migration required. Live Git operations remain unavailable.

## Phase 03 verification

2026-12-28 · [Git knowledge and indexing](../AGENT_GROUPS.md#git-knowledge-and-indexing), scoped inventory, review metadata, revision freshness, indexing error categories and document locators. [Migration 018](../../../services/ai_agent/storage/migrations/018_git_source_reviews.sql) was tested in disposable databases. No live project documents were installed.

- `.venv/bin/python -m unittest tests.test_ai_rag.OfflineTests` passed 4 tests.
- `bash scripts/check-ai-rag.sh` passed 33 checks across four groups. Verified opposing policies, private documents from two accounts in one profile, missing evidence, citation locations, duplicate import, malformed PDF, source and skill revocation, MiniLM and ChromaDB failures, and stale reviews after reindexing.
- `RUN_AI_WEB=1 bash scripts/check-ai-rag.sh` with local Chromium passed all 33 tests including upload, duplicate handling, preview, review, reindex and profile switching.
- `RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh` passed 40 tests with migrations run twice. Suites overlap and use a test inference client. Ruff, TypeScript, Prettier, build, Markdown links and whitespace checks passed.

## Phase 04 verification

2026-12-28 · Migration 019, read-only assignments, connection probes and versioned UI. Real disposable local Git and PostgreSQL. GitHub Enterprise and GitLab used HTTP contract fixtures only. RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh passed 42 checks with repeat migrations. Focused tests.test_git_agent rerun passed 3 including redaction and revalidation. RUN_AI_WEB=1 bash scripts/check-ai-rag.sh passed all 34 after updating the old unavailable text assertion. Ruff and TypeScript passed.

## Phase 05 verification

2026-12-28 · Five explicit repository read skills, pinned Chat reference, reauthorized plain text display and pagination. RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh passed 45 checks including dirty local repository invariants, ambiguity, denial and GitLab HTTP fixtures. RUN_AI_WEB=1 bash scripts/check-ai-rag.sh passed 35 including project Chat. TypeScript and Ruff passed. No live external server was tested.

## Phase 06 verification

2026-12-28 · Six history skills, migration 020 and Chat result display. Compared real local merge parents, order, rename, annotated tag, blame and release range. Verified restricted metadata, missing and shallow history, moved refs and idempotent observations. GitHub Enterprise and GitLab metadata used contract fixtures only. Remote detail is head-only. Blame and release ranges are local only. RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh passed 47 checks with repeat migrations. RUN_AI_WEB=1 bash scripts/check-ai-rag.sh passed 35 browser tests. bash scripts/check-ai-rag.sh passed 33 checks across four groups. Ruff, TypeScript, Prettier, whitespace and 293 Markdown paths passed. No persistent deployment was changed.

## Phase 07 verification

2026-12-28 · Migration 021, static parsing, source snapshots, indexing controls and read-only Knowledge status. The new tests in tests/test_git_index.py exercised a disposable local Git repository, PostgreSQL, MiniLM and ChromaDB. Verified Python, TypeScript and C# symbols and imports, malformed syntax fallback, duplicate paths with identical content, exclusions, commit and line locators, actual token totals, denial, policy retirement, concurrent writer rejection, interrupted vector writes, simulated worker restart, reuse and missing-vector repair.

- bash scripts/check-ai-rag.sh passed 34 checks across five groups. bash scripts/check-ai-storage.sh passed the service recreation check.
- RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh passed 47 checks with repeat migrations. RUN_AI_WEB=1 bash scripts/check-ai-rag.sh passed 35 browser tests including snapshot publication, reuse and Knowledge.
- TypeScript build, Ruff, Prettier, whitespace and 294 local Markdown paths passed. No live external providers or persistent deployment were changed. Hybrid retrieval remains Phase 08.

## Phase 08 verification

2026-12-28 · Three indexed search skills, scoped reciprocal rank fusion, current generation and live blob checks, Reviewer replay and plain-text source citations in Chat. The fixed query set in tests/test_git_search.py returned the expected first source for 5/5 cases (path, qualified Python symbol, C# symbol, paraphrase and architecture). This is focused verification only. See the [Phase 17 results](RELEASE.md).

- Verified CFW/FLeaT isolation with identical symbol names, changed heads, revoked grants during ranking and review, altered text, stale vector IDs, unavailable ChromaDB, hostile source comments, no evidence and one metered MiniLM call without replay charges. Used disposable local repositories, PostgreSQL and ChromaDB. No live external provider or BMF call.
- RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh passed 47 checks. bash scripts/check-ai-rag.sh passed 36 across five groups. RUN_AI_WEB=1 bash scripts/check-ai-rag.sh passed 35 browser tests including refresh and no-match handling. bash scripts/check-ai-storage.sh passed service recreation. TypeScript build, Ruff, Prettier, whitespace and 298 local documentation paths passed. No persistent deployment changed.

## Phase 09 verification

2026-12-28 · Endpoint summaries, bounded patch citations, affected symbols and isolated local three-way text checks. Disposable Git tests covered divergent, identical and unrelated histories, exact and restricted renames, deletions, binary, oversized and sensitive content, non-overlapping and conflicting edits, a moving ref and stale pins. The dirty worktree, index bytes and refs were unchanged by comparisons. GitHub Enterprise and GitLab endpoint comparisons used offline contract fixtures. Remote conflict analysis is unsupported.

- RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh passed 50 checks. bash scripts/check-ai-rag.sh passed 36 across five groups. RUN_AI_WEB=1 bash scripts/check-ai-rag.sh passed 35 Chromium tests including patch display and conflict guidance. TypeScript build, Ruff, Prettier, whitespace and 303 local documentation paths passed. No live provider, persistent deployment or schema change.

## Phase 10 verification

2026-12-28 · Five read-only PR/MR skills and a repository option. Offline GitHub Enterprise and GitLab fixtures covered clean and defective changes, stale heads, forks, description injection, filtered discussion, throttling, pagination and GET-only transport. Cross-repository requests are excluded. Review scope is limited to Python zero divisors and debugger calls.

- RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh passed 51 tests. RUN_AI_WEB=1 bash scripts/check-ai-rag.sh passed 35 browser tests including unsupported local requests. Focused PostgreSQL rerun passed 11 Git tests after syntax refinement. TypeScript build, Ruff, Prettier and whitespace passed. No live providers or deployment.

## Phase 11 verification

2026-12-28 · Static Python, TypeScript and npm dependency and change-impact reads. Verified scoped cycles, shared consumers, exact moves, disconnected packages, dynamic imports, hidden subtrees, evidence chains, test candidates, stale heads and traversal limits. C# resolution and dynamic execution are outside coverage.

- RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh passed 51 tests. bash scripts/check-ai-rag.sh passed 37 checks. Focused impact and depth checks passed. RUN_AI_WEB=1 bash scripts/check-ai-rag.sh passed 35 tests on an isolated rerun after a document activity request lost its connection during concurrent suites. TypeScript, Ruff, Prettier, whitespace and local Markdown links passed.

## Phase 12 verification

2026-12-28 · Migration 022, authorized manual and opt-in scheduled refresh, freshness UI, leased attempts, cancellation and content-based MiniLM reuse. Disposable Git, PostgreSQL and ChromaDB verified overlap, unchanged heads, a deleted branch, unrelated replacement history, parser change, interrupted publication, HTTP cancellation, revocation, provider outage, backoff and recovery. A rename plus deletion, edit and addition reused one chunk and embedded only two. Retries rebuild from complete generations.

- RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh passed 51 checks, including repeated migrations. bash scripts/check-ai-rag.sh passed 39 across five groups. RUN_AI_WEB=1 bash scripts/check-ai-rag.sh passed 35 browser tests including manual sync and schedule controls. bash scripts/check-ai-storage.sh verified persistence across recreation. TypeScript build, Ruff, Prettier, whitespace and 369 local documentation paths passed. Vite reported bundle size and dependency directive warnings. No persistent deployment, production migration, timer installation or live provider calls.

## Phase 13 verification

2026-12-28 · Migration 023, reviewed source nominations, explicit approval, fixed safety and evidence checks, replacement, withdrawal, rollback and scoped Chat lookup. Verified rejection, unauthorized and duplicate decisions, failed regression, conflicting candidates, retraction, CFW/FLeaT isolation, citation and ACL revocation. The original source remains independently readable under its own permissions.

- RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh passed 51. bash scripts/check-ai-rag.sh passed 40. Four Git Chromium tests passed using the web fixture, including nomination and publication. Five isolated rule checks, TypeScript, Ruff, Prettier and whitespace passed. No paid inference or deployment.

## Phase 14 verification

2026-12-28 · Migration 024, read-only pinned Git Playground and versioned component evaluation with lesson publication gate. The initial suite detected six sensitive directory cases. After tightening the shared filter, 250/250 deterministic cases passed (120 Git, 100 repository, 45 citation and 30 disclosure checks, overlapping). Empty, incomplete, missing citation, skipped, blocked publication, rerun, restricted report, stale pin and mutation denial tests passed. This measures components only. Model answer quality, live providers and write approvals remain unevaluated.

- RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh passed 53, bash scripts/check-ai-rag.sh passed 40, four Git browser tests passed including a pinned source reveal and evaluation. TypeScript build, Ruff, Prettier, whitespace and documentation links passed. No production deployment.

## Phase 15 verification

2026-12-29 · Git overview and seven monitoring views now reuse persisted events, ledger entries and authorized index metadata. Verified terminal run and retry accounting, session reuse, provider measurements, denials, timeouts, partial outcomes, Playground separation, refresh, account changes and scoped log export. The browser suite exposed an unnecessary request without a registered Git role. The panel now checks the registry. The shared browser fixture uses a higher request budget for its single test account. Production limits are unchanged.

- RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh passed 54. bash scripts/check-ai-rag.sh passed 40. bash scripts/check-ai-storage.sh passed. RUN_AI_WEB=1 bash scripts/check-ai-rag.sh passed all 35 Chromium tests and built the UI. Four focused provider and impact tests and three operations tests passed. Ruff, Prettier, whitespace and local links passed. Browser checks used disposable services and a local repository. Failure cases were also checked at the backend. No paid inference, live remote provider or deployment check.

## Phase 16 verification

2026-12-29 · Verified the eight [managed local actions](../WEB.md#managed-local-actions) on disposable Git stores with a PostgreSQL review provider. Each operation exercised approval, rejection, expiry, digest mismatch, changed head and index, revoked writer, protected target, concurrent duplicate decisions, lost response and replay. Each approved race dispatched once. Unknown outcomes block further writes until reconciled. No reset, force push, branch deletion or unattended write handler. GitHub and GitLab remain read-only. Local reviews are internal. No live credentials or deployment changes.

- RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh passed 55 after updating the catalog assertion. Two additional tests passed via .venv/bin/python -m unittest tests.test_git_managed and now run in the script. bash scripts/check-ai-rag.sh passed 40. bash scripts/check-ai-storage.sh passed. RUN_AI_WEB=1 bash scripts/check-ai-rag.sh passed 35 Chromium tests including rejection and approval, repeated after preview changes. No skips. Ruff, TypeScript, Prettier, whitespace and local file references passed.

## Phase 17 release review

2026-12-29 · [Release evidence and commands](RELEASE.md). Added the migration and rollback test, per-account approval mode, a locked profile recheck and operator guidance. The final build passed 250/250 component cases, the 58 backend and migration checks, 40 retrieval checks, 35 Chromium checks, storage recreation and the image restore drill. The additional unit suite passed 22 with one opt-in live BMF test skipped. No observed unauthorized disclosure or write. Remote write adapters remain disabled. All three runtime image gates failed. Keep Phase 17 blocked pending patched images, rescans and recovery verification. No production release.
