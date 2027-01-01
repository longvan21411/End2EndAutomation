# React/Node.js Expert Agent implementation status

**16 of 17 phases verified.** Phase 17 is blocked on image security and independently graded live evidence. All 24 skills remain registered.

## Existing baseline

- [React/Node.js v1](../../../services/ai_agent/agents/system/react_express.py) supplies the role `react_express` with `web_review`. It prompts BMF to examine state, effects, requests, middleware and responses and suggest a regression test. Its matcher recognizes React, JSX, TSX, specific Express terms and explicit Node.js requests. See the [catalog comparison](ARCHITECTURE.md#phase-02-implementation).
- [Selection](../../../services/ai_agent/agents/domains.py) checks assistant grants and chooses one primary specialist. The [dispatcher](../../../services/ai_agent/agents/execution.py) bounds searches and tool-free inference. Authorized document retrieval can support an answer. This path has no browser, test runner, live repository inspection or patch handler.
- [Domain tests](../../../tests/test_ai_domains.py), [System Agent details](../AGENT_GROUPS.md#inspect-a-system-agent) and [Git capabilities](../git-agent/IMPLEMENTATION_STATUS.md) are reuse candidates. Their status does not verify this roadmap. Check Git release blockers before depending on a deployment.
- The [web workspace](../../../web/package.json) uses React, TypeScript, Vite and Playwright. The application API remains Flask. Node.js and Express projects are analysis targets.

## Phase register

Follow the [plan](IMPLEMENTATION_PLAN.md) and [verification rules](MASTER_PROMPT.md#verification-rules). Use Pending, In progress, Blocked or Verified. Update the count and reopen invalidated rows when evidence changes.

| Guide | Status | Evidence or blocker |
|---|---|---|
| [01 · Existing implementation audit and reusable architecture](phases/01.md) | Verified | [Compatibility audit](BASELINE.md) and [test results](#phase-01-verification) |
| [02 · Agent identity, configuration and skill registry](phases/02.md) | Verified | [Catalog comparison](ARCHITECTURE.md#phase-02-implementation) and [test results](#phase-02-verification) |
| [03 · Official knowledge management and versioning](phases/03.md) | Verified | [Official knowledge](KNOWLEDGE.md) and [test results](#phase-03-verification) |
| [04 · Git Agent and repository integration](phases/04.md) | Verified | [Project profiles](PROJECT_PROFILES.md) and [test results](#phase-04-verification) |
| [05 · JavaScript/TypeScript AST and dependency analysis](phases/05.md) | Verified | [Static analysis](PROJECT_PROFILES.md#static-analysis-at-a-pinned-revision) and [fixture results](#phase-05-verification) |
| [06 · React component, hooks and state analysis](phases/06.md) | Verified | [Static React reports](REACT_ANALYSIS.md) and [verification](#phase-06-verification) |
| [07 · Node.js and Express backend analysis](phases/07.md) | Verified | [Server reports](NODE_ANALYSIS.md) and [verification](#phase-07-verification) |
| [08 · Frontend-to-backend request tracing](phases/08.md) | Verified | [Request traces](API_TRACING.md) and [verification](#phase-08-verification) |
| [09 · Browser debugging and Playwright integration](phases/09.md) | Verified | [Browser jobs](BROWSER_DEBUG.md) and [verification](#phase-09-verification) |
| [10 · Automated code review and performance analysis](phases/10.md) | Verified | [Operations](REVIEW_AND_VERIFICATION.md) and [verification](#phase-10-verification) |
| [11 · Test generation and isolated execution](phases/11.md) | Verified | [Operations](REVIEW_AND_VERIFICATION.md) and [verification](#phase-11-verification) |
| [12 · Patch generation and verification](phases/12.md) | Verified | [Operations](REVIEW_AND_VERIFICATION.md) and [verification](#phase-12-verification) |
| [13 · Knowledge synchronization and lessons learned](phases/13.md) | Verified | [Operations](PROJECT_MEMORY.md) and [verification](#phase-13-verification) |
| [14 · Agent Management UI and configuration](phases/14.md) | Verified | [Operations](DASHBOARD.md) and [verification](#phase-14-verification) |
| [15 · Monitoring, traceability and token reporting](phases/15.md) | Verified | [Operations](MONITORING.md) and [verification](#phase-15-verification) |
| [16 · Human-approved code modifications](phases/16.md) | Verified | [Operations](REVIEW_AND_VERIFICATION.md#private-staging) and [verification](#phase-16-verification) |
| [17 · Expert evaluation and production readiness](phases/17.md) | Blocked | [Release decision](RELEASE.md) and [verification](#phase-17-verification) |

## Evidence format

For each phase record date, revision or working tree, delivered scope, commands, environment, pass/fail/skip counts, denial and recovery checks, remaining risks and links to sanitized evidence. Name the missing prerequisite and next recovery action for a blocked row.

## Phase 01 verification

2026-12-29 · Working tree based on `508f7bd`. Added [regression fixtures](../../../tests/test_ai_domains.py) and documented the shared review path. No production, schema or configuration changes.

- `.venv/bin/python -m unittest tests.test_ai_domains` — 9 passed, 8 database cases deferred to the isolated suite. React and CI/CD share the contract. Mixed prompts, denied grants, exhausted budgets and missing evidence behaved as expected.
- `bash scripts/check-ai-chat.sh` — disposable PostgreSQL, migrations applied twice, 1 upgrade test passed. Main suite 60 passed, 0 failed, 1 optional .NET MCP catalog integration skipped (RUN_MCP_CATALOG unset). All 8 domain integration tests ran. Replaying a completed General request preserved one workflow, one saved message pair, one tool-free inference and one provider usage row. Checked the stored specialist, plan, evidence and remaining searches. The test uses a simulated BMF response. MCP catalog execution is outside this tool-free phase.
- `.venv/bin/ruff check tests/test_ai_domains.py` and `.venv/bin/ruff format --check tests/test_ai_domains.py` passed. Local documentation links and whitespace checked. No open Phase 01 blockers.

## Phase 02 verification

2026-12-29 · Working tree based on `508f7bd`. Updated the specialist name, routing, review metadata and management UI. The original role, grant, version and checkpoint keys remain intact. No migration or new job runner.

- `.venv/bin/python -m unittest tests.test_ai_domains` — 11 passed, 8 PostgreSQL cases deferred to the suite below. Covered explicit Node.js spellings, generic node, legacy routing, Git precedence, all 23 unavailable declarations and unchanged pinned hashes.
- `bash scripts/check-ai-chat.sh` — 1 upgrade test passed. Main suite 62 passed, 0 failed, 1 optional .NET MCP catalog test skipped (RUN_MCP_CATALOG unset). PostgreSQL replay, unauthorized changes, invalid limits, disabled profiles and restored effective grants passed. Revision 4 records the editor and restored revision 1. BMF responses simulated.
- `RUN_AI_WEB=1 bash scripts/check-ai-rag.sh` — build and 36 Playwright tests passed, including skill discovery, agent selection and Git regressions. The default Chromium build was absent. Reran with CHROMIUM_PATH pointing to installed headless shell 1223 and LD_LIBRARY_PATH set to its supporting libraries. Vite emitted non-fatal module directive warnings.
- Ruff, Prettier, local links, whitespace and comparison of the 23 declared IDs to the requirements passed. No open Phase 02 blockers.

## Phase 03 verification

2026-12-29 · Working tree based on `508f7bd`. Added migration 027, admin publication and retirement APIs, scoped version selection, citation checks and an owner-filtered Data Explorer projection. See [operations](KNOWLEDGE.md) and [automated cases](../../../tests/test_ai_official.py).

- `.venv/bin/python -m unittest tests.test_ai_official.Policy tests.test_ai_domains tests.test_ai_decision` — 20 passed, 9 database checks deferred to integration. Checked source allowlist, redirect refusal, content integrity, heading boundaries and numeric compatibility.
- `bash scripts/check-ai-chat.sh` — populated schema upgrade and cold rollback check passed. Migrations applied twice. Legacy document, session and meter data survived with zero implicit approvals. Main suite 62 passed, 0 failed, 1 optional .NET MCP catalog check skipped (RUN_MCP_CATALOG unset).
- `bash scripts/check-ai-rag.sh` — 46 passed across five groups (12, 5, 18, 4, 7). Disposable PostgreSQL and ChromaDB with real MiniLM indexing. Two incompatible React sections resolved to their respective approved URLs and headings, including separate CFW and FLeaT assignments. The React 18 fixture produced one chunk with measured tokens. Repeating it left one indexing usage record and no second vector write. Hostile text stayed in untrusted evidence. Withdrawal during inference suppressed the stale draft.
- MiniLM and ChromaDB failure simulations preserved revision 1. After interruption following the vector upsert, reconciliation cleared staged work, revision 1 remained searchable and retry activated revision 5. Ruff, whitespace and documentation checks passed.
- Upstream responses and BMF output used test fixtures. No live publisher connectivity or model accuracy claim. No production imports or deployment. No open Phase 03 blockers.

## Phase 04 verification

2026-12-29 · Working tree based on `508f7bd`. Added a [scoped profile API](PROJECT_PROFILES.md), shared Git snapshot authorization, static monorepo observations and migration 028. No new Chat grants, automatic repository reads, package execution or production deployment.

- `.venv/bin/python -m unittest tests.test_ai_web_profile.StaticProfile tests.test_ai_domains` — 13 passed, 8 database tests deferred to integration. The initial remote test used an invalid nested entry in a root tree. After correcting the fixture, both GitHub and GitLab adapter contracts passed with simulated transport.
- `bash scripts/check-ai-chat.sh` — populated upgrade and rollback check passed. New cache empty on upgrade. Main suite 62 passed, 0 failed and 1 optional .NET MCP catalog test skipped (RUN_MCP_CATALOG unset).
- `bash scripts/check-ai-rag.sh` — 52 passed across five groups (18, 5, 18, 4, 7). The [profile fixtures](../../../tests/test_ai_web_profile.py) used disposable committed Git objects, PostgreSQL and ChromaDB. Verified CFW and FLeaT with overlapping paths, restricted trees, symlink exclusion, substituted IDs, moved heads, revoked cache access, individually granted history/search/impact, and authorized text-only review without Git. Provider credentials and scripts stayed outside the profile.
- Fixture evidence included `apps/ui/package.json` declaring React ^18.0.0, `package-lock.json` resolving 18.3.1, `.nvmrc` pinning 20.10.0, and `apps/api/routes.ts` line 1 containing a GET /hello candidate. The tests compared returned revisions to the actual fixture commit. No live remote provider or deployed runtime was measured.
- Ruff checks, shell syntax, whitespace and local documentation links passed. No open Phase 04 blockers.

## Phase 05 verification

2026-12-29 · Working tree based on `508f7bd`. Registered [two independent read skills](PROJECT_PROFILES.md#static-analysis-at-a-pinned-revision). Existing User Agents keep their grants and review behavior. No new migration was needed. Analyzer-specific JSON views reuse migration 028. The parser stamp is `tree-sitter-0.25.2/py0.25.0/ts0.23.2/cs0.23.1/chunks-v2`. Refresh existing Git indexes before using indexed evidence.

- `.venv/bin/python -m unittest tests.test_ai_web_profile.WebGraph tests.test_ai_domains tests.test_ai_web_profile.StaticProfile` — 15 passed and 8 database tests deferred to integration. A separate native parser probe with a one-microsecond budget on 14,000 JavaScript statements raised TimeoutError.
- The [hand-labeled fixture](../../../tests/test_ai_web_profile.py) matched 4/4 declaration names, files and line spans, 7/7 import outcomes and 3/3 reverse consumers of `b.js` including depths. Five imports resolved. Two remained unknown, a computed import and an external React package with only a declared range. Tests cover duplicate names, cycles, aliases, re-exports, lexical call candidates, skipped oversized input, syntax errors, bounded traversal and a subprocess guard. These are fixture results only.
- `bash scripts/check-ai-chat.sh` — migrations applied twice, populated upgrade and rollback passed, then 62 passed with 1 optional .NET MCP catalog test skipped because RUN_MCP_CATALOG was unset.
- `RUN_AI_WEB=1 bash scripts/check-ai-rag.sh` — production build and all 36 Playwright tests passed with CHROMIUM_PATH pointing to the installed headless shell 1223 and LD_LIBRARY_PATH set to its supporting libraries. The skills view showed three registered skills and 21 planned entries.
- `bash scripts/check-ai-rag.sh` — 55 passed across five groups (21, 5, 18, 4, 7) using disposable PostgreSQL, ChromaDB and Git repositories. Verified independent grants, forbidden target redaction, timeout recovery, unchanged cache timestamp on reuse, parser change, rename, removal and revocation. The final lexical linking changes also passed the 21-test Git and profile group.
- Ruff check and format, Prettier, whitespace and 356 local file references passed. No deployment or live repository reindex was performed.

## Phase 06 verification

2026-12-29 · Working tree based on `508f7bd`. Added [six individually granted static reports](REACT_ANALYSIS.md) using the Phase 05 tree and authorized snapshot service. Existing Chat permissions, metering and historical profiles remain unchanged. Migration 028 provides the cache. No new schema or deployment was needed.

- `.venv/bin/python -m unittest tests.test_ai_web_profile.WebGraph tests.test_ai_domains tests.test_ai_web_profile.StaticProfile` — 20 passed, 8 database tests deferred to integration. Both [expected trigger paths](REACT_ANALYSIS.md#labeled-submission-fixture) matched the handler range and exact state write and render byte spans. Healthy controls raised no findings. Covered stable setter and ref exceptions, optional chaining, async error handling, aliases, effects, lazy loading, unknown custom hooks and inline UI checks. These are static fixture results. No browser reproduction of the fixture was attempted.
- `bash scripts/check-ai-chat.sh` — migrations applied twice, populated upgrade and rollback passed, 62 tests passed and one optional .NET MCP catalog test skipped because RUN_MCP_CATALOG was unset.
- `RUN_AI_WEB=1 bash scripts/check-ai-rag.sh` — build and all 36 Playwright tests passed with CHROMIUM_PATH set to installed headless shell 1223 and LD_LIBRARY_PATH set to its supporting libraries. Agent Management listed nine registered skills and 15 planned skills.
- `bash scripts/check-ai-rag.sh` — 61 passed across five groups (27, 5, 18, 4, 7). Verified all six grant checks, cache reuse, project isolation, hidden path exclusion, stale SHA rejection and revocation with temporary services.
- Ruff checks and formatting, Prettier, local documentation links and whitespace passed. No open Phase 06 blockers.

## Phase 07 verification

2026-12-29 · Working tree based on `508f7bd`. Added [six individually granted server reports](NODE_ANALYSIS.md) under `react_express`. The reports use the existing snapshot cache and scoped Git reads. No profile defaults, schema, Chat inference or token accounting changed.

- `.venv/bin/python -m unittest tests.test_ai_web_profile.WebGraph tests.test_ai_domains tests.test_ai_web_profile.StaticProfile` — 26 passed, eight database checks deferred to integration. Covered nested mounts, middleware order, async forwarding with Express 4, 5 and ambiguous declarations, input keys, socket events, duplicate sends, early returns, listener cleanup, query fan-out, transactions, cache calls, inaccessible imports and bounded expansion. Clean controls passed. These fixtures establish static evidence only.
- `bash scripts/check-ai-chat.sh` — migrations twice and populated upgrade and rollback passed. 62 tests passed and one optional .NET MCP catalog test skipped with RUN_MCP_CATALOG unset.
- `RUN_AI_WEB=1 bash scripts/check-ai-rag.sh` — production build and 36 Playwright tests passed using CHROMIUM_PATH for installed headless shell 1223 and LD_LIBRARY_PATH for its libraries. The catalog displayed 15 registered skills and nine planned skills.
- `bash scripts/check-ai-rag.sh` — 67 passed in five groups (33, 5, 18, 4, 7). The disposable repository fixtures verified all six new skill grants, project denial, revocation, cache reuse, hidden path exclusion, pinned version evidence and stale revision rejection.
- Ruff, Prettier, local documentation links and whitespace checks passed. No open Phase 07 blockers.

## Phase 08 verification

2026-12-29 · Working tree based on `508f7bd`. Added [static API contract traces](API_TRACING.md) under `react_express` for a single authorized revision. The existing PostgreSQL snapshot cache and source policy apply. No schema changes, new model calls or default grants.

- `.venv/bin/python -m unittest tests.test_ai_web_profile.WebGraph tests.test_ai_domains tests.test_ai_web_profile.StaticProfile` — 32 passed, eight database tests deferred to integration. Both Enter and click linked the same POST, router mount, middleware, return, JSON decode, state write and render. Both flagged the missing response field. The corrected fixture had no contract findings. Checked HTML, authentication, overlapping routes, redirects, dynamic methods, Flask, external services, proxy rewrites, payload keys, Axios, cancellation and retry hints, socket pairings and limits.
- `bash scripts/check-ai-chat.sh` — migrations twice and populated upgrade and rollback passed. 62 tests passed and one optional .NET MCP catalog test skipped with RUN_MCP_CATALOG unset.
- `RUN_AI_WEB=1 bash scripts/check-ai-rag.sh` — build and 36 Playwright tests passed with CHROMIUM_PATH pointing to installed headless shell 1223 and LD_LIBRARY_PATH to its supporting libraries. Agent Management displayed 16 registered and eight planned skills. These are workspace regression tests. The [blank-reply scenario](API_TRACING.md#annotated-blank-reply-scenario) awaits isolated browser verification in Phase 09.
- `bash scripts/check-ai-rag.sh` — 74 passed across five groups (40, 5, 18, 4, 7). Verified scoped Git access, hidden path exclusion, cross-project denial, cache reuse, backend grant removal, contract revocation and stale revision rejection against disposable services.
- Ruff, Prettier, local documentation links and whitespace checks passed. No open Phase 08 blockers.

## Phase 09 verification

2026-12-29 · Working tree based on `508f7bd`. Added [browser_debug](BROWSER_DEBUG.md), a separate worker and [migration 029](../../../services/ai_agent/storage/migrations/029_agent_jobs.sql). No deployed project was enabled or migrated. The disposable test application uses a guest session and a real React bundle.

- `.venv/bin/python -m unittest tests.test_ai_browser.Boundary tests.test_ai_web_profile.WebGraph tests.test_ai_domains tests.test_ai_web_profile.StaticProfile` — 33 passed, eight database cases deferred to integration. Rejected custom steps, origins, URLs, invalid trace IDs, unexpected fields and unsupported pass claims.
- `bash scripts/check-ai-chat.sh` — migrations twice and populated upgrade and rollback passed. Verified the new table starts empty while earlier data survives. 62 passed and one optional .NET MCP catalog check skipped with RUN_MCP_CATALOG unset.
- `bash scripts/check-ai-rag.sh` — 74 passed across five groups (40, 5, 18, 4, 7), including scoped Phase 08 tracing.
- `RUN_AI_WEB=1 bash scripts/check-ai-rag.sh` — build and 36 workspace Playwright tests passed with CHROMIUM_PATH pointing at installed headless shell 1223 and LD_LIBRARY_PATH to its libraries. Agent Management displayed 17 registered and seven planned skills.
- `bash scripts/build-browser-runner.sh` — offline Linux build using the same shell and libraries. Browser 148.0.7778.96, Playwright Core 1.66.1, manifest SHA-256 `1cde509eca7bcb8057cdab105ae26745bd67029ad7bee47b7306190e87f0fe12`. The scenario digest also covers the target, scope, profile, ref and trace ID, so a fresh disposable project produces a new value.
- `BROWSER_TEST_IMAGE=sha256:62c034512d4244f99429a8c18999f2687bfef977cd40235193f4e14762718779 bash scripts/check-browser-jobs.sh` — four tests passed and teardown exited successfully in the final run. A previous shell invocation was edited during execution and exited after its assertions. The clean rerun verified cancellation while running and queued, duplicate submission, abandoned lease recovery, startup failure, timeout, expiry, owner isolation, revocation and moved head rejection. Checked both named containers were gone for every executed case.
- Both Enter and click passed for healthy and slow responses. The browser correctly reported failed assertions for a missing field, page unmount, empty reply and HTTP 500. Both redirect and off-list cases were blocked. The missing-field scenario digest was `530002b3e4bb16fcc8f7d5cead8107d640dcff75edc2607b5db3c82fff738207`. The unmount scenario digest was `922c63e6f6998abb295bc0682181b49b8b099a36eefe8cbf82b1d5966c0f2224`. Verified mapped exception line, console error marker, request status, DOM assertions, trigger spans and absence of private fixture values.
- Disposable database volumes were removed. No raw captures or screenshots were kept. Normal runs allow 24 hours of access to structured evidence and require periodic worker sweeps for deletion. Ruff, Prettier, shell syntax, local documentation links and whitespace passed. No open Phase 09 blockers.

## Phase 10 verification

2026-12-29 · Working tree based on `508f7bd`. Verified three independently granted read handlers using authorized Git endpoint comparisons. The seeded change and AST fixtures flagged eight of eight labeled risks, zero misses and zero false positives (8/8 precision on these fixtures only). Clean comparison and unchanged lines yielded no findings. The first integration run exposed an ordering tie, now resolved in favor of the unchecked reply. Tested missing grants, hidden dependency, affected test, stale endpoints, fresh graph without cache, malformed metrics, mismatched environments, noisy and repeatable samples. No publisher exists in these handlers.

- `.venv/bin/python -m unittest tests.test_ai_web_profile.ChangeMetrics tests.test_ai_domains` passed 13 with eight database cases deferred. `bash scripts/check-ai-chat.sh` passed upgrade and rollback, then 62 passed with optional .NET catalog skipped.
- `bash scripts/check-ai-rag.sh` passed 76 (42, 5, 18, 4, 7). `RUN_AI_WEB=1 bash scripts/check-ai-rag.sh` with the Phase 09 Chromium overrides built the workspace and passed 36 Playwright cases. Ruff, local links and whitespace passed. No production measurement claims.

## Phase 11 verification

2026-12-29 · Working tree based on `508f7bd`. Verified `reply-v1` using the offline runner `sha256:0f62ac5aa48c7d908bc2afc10d42963f67c6019b01e8aa8bcd8991deb513cb48`. An initial report rejected truncated e2e names. Fixed both parsers and rebuilt. No production targets enabled.

- `.venv/bin/python -m unittest tests.test_ai_suites.Validation` passed. `BROWSER_TEST_IMAGE=<pinned ID> bash scripts/check-browser-jobs.sh tests.test_ai_suites` passed four checks including duplicate submission, revocation, script denial, missing image, cancellation, cleanup, skipped and empty output, output limits, actual PID cap 96 and loopback only. Shared checkout remained clean. Repeating with `tests.test_ai_browser` passed all four browser and broker checks.
- Node 24.22.2 generated test digest `1f5f70be3898702f4e740648389a3c5cba04b64bb7f119f30628e60373439060` matched across both pinned commits. Broken helper passed 1/3 unit, 1/2 component, 1/2 API and 1/2 browser cases in 3216 ms. Guarded helper passed 3/3, 2/2, 2/2 and 2/2 in 3606 ms. No skips. Verified the generated file and results in owner-scoped job artifacts. Disposable fixtures removed.
- `bash scripts/check-ai-chat.sh` passed migration and upgrade checks, 62 passed with one optional MCP skip. `RUN_AI_WEB=1 bash scripts/check-ai-rag.sh` with Phase 09 overrides built and passed 36 Playwright cases. Ruff, Prettier, shell syntax, links and whitespace passed.

## Phase 12 verification

2026-12-29 · Working tree based on `508f7bd`. Verified the source-only reply-v1 guard. [Proposal implementation](../../../services/ai_agent/runner/proposals.py) and [tests](../../../tests/test_ai_suites.py) cover digest binding, stale base, revocation, denied paths and edits, an ineffective edit, blocked input hash mismatch, correct fix, unrelated escaping control and unchanged Git state. The static review also recognizes the generated guard. No production targets or managed writes.

- Offline build with Phase 09 overrides produced `sha256:a882c0bc68c84f342089193e2ffa1b24509dfcba6e36ac8a60d63ccf9bf7c3de`. `BROWSER_TEST_IMAGE=<pinned ID> bash scripts/check-browser-jobs.sh tests.test_ai_suites` passed eight tests in the final run. The same command with `tests.test_ai_browser` passed four. No fixture volumes retained.
- Proposal `b9e197bee332ed40839eb0eff0d97dc0e94c40c81bb13b5eb72f5e83f02ffafc` used suite `92517b39bc25975138825ddc123d9985e61ee62448c0a906728cca6cd7b218d0` in both builds. The proposal digest changes with the regression run. Both builds and type checks passed. Before (2837 ms), 1/3 unit, 2/3 component, 1/2 API and 1/2 browser passed. After (3362 ms), 3/3, 3/3, 2/2 and 2/2 passed. No skips. The owner-scoped artifact retained the proposal and exact matrix during the disposable run.
- `bash scripts/check-ai-chat.sh` passed migration and populated upgrade checks, 62 passed with the optional .NET MCP catalog skipped. `bash scripts/check-ai-rag.sh` passed 77 (43, 5, 18, 4, 7). `RUN_AI_WEB=1 bash scripts/check-ai-rag.sh` with Phase 09 overrides built and passed 36 cases, including all 24 registered skills. Ruff, Prettier, shell syntax, local links and whitespace passed.

## Phase 13 verification

2026-12-29 · Working tree based on `508f7bd`. Migration 030, transactional Git refresh projections and reviewed reply-v1 memory. Explicit approved retrieval only. No production sync or deployment.

- `.venv/bin/python -m unittest tests.test_ai_domains` passed 11, eight database tests deferred. `bash scripts/check-ai-chat.sh` verified populated upgrade and rollback, 62 passed, optional .NET catalog skipped.
- `bash scripts/check-ai-rag.sh` passed 78 (44, 5, 18, 4, 7). Verified duplicate reuse without another embedding call, positive recorded MiniLM usage for new chunks, schedule, movement, cancellation, denial during sync, interrupted publication preserving the old SHA, React package upgrade and deleted route disappearing from the refreshed graph. Official version replacement, outage recovery and retirement passed.
- Phase 12 BROWSER_TEST_IMAGE with `bash scripts/check-browser-jobs.sh tests.test_ai_suites.Jobs.test_proposal` passed. Verified real before and after results, consent, separate reviewer, rejection, supersession, rollback, expiry, withdrawal, revoked source and cross-project denial. No extra lesson embeddings. Ruff, local links and whitespace passed.

## Phase 14 verification

2026-12-29 · Working tree based on `508f7bd`. Added the scoped management views. Evaluations and managed writes remain disabled. No new default grants.

- `RUN_AI_RAG=1 BROWSER_TEST_IMAGE=<Phase 12 image> bash scripts/check-browser-jobs.sh tests.test_ai_web_profile.Projects.test_dashboard` passed the PostgreSQL API matrix for history, ledger, knowledge, source revision, browser and test metadata, including missing grants and wrong project. Other views reuse the previously verified scoped report and lesson endpoints.
- `RUN_AI_WEB=1 bash scripts/check-ai-rag.sh` with the installed Chromium overrides built and passed the 36 existing cases including editor, stale revision, account change, reader restrictions and restore. The new case exposed same-page fragment navigation and exact selector labeling. Added hash navigation and explicit selector labeling. The focused rerun with `AI_WEB_GREP='React expert'` passed keyboard selection, deep link, reload, 390px layout, project change, disabled evaluation, service outage recovery, API total and tab checks. Vite warns about bundle size and ignored module directives. Ruff, Prettier, whitespace and local documentation links passed.

## Phase 15 verification

2026-12-29 · Working tree based on `508f7bd`. Migration 031 adds operation correlation and worker poll timestamps. Explicit workflow associations only. No deployment or production migration. Worker polls measure activity, not runner readiness.

- `bash scripts/check-ai-chat.sh` verified migration replay, populated upgrade and cold rollback. 63 tests passed with the optional .NET MCP catalog skipped. `bash scripts/check-ai-rag.sh` passed 79 (45, 5, 18, 4, 7). `bash scripts/check-ai-storage.sh` verified PostgreSQL and ChromaDB persistence after recreation.
- Phase 12 BROWSER_TEST_IMAGE with `bash scripts/check-browser-jobs.sh tests.test_ai_browser tests.test_ai_suites` passed 12 cases including cancellation, failure, timeout, rejected lesson, verification evidence and cleanup. Five focused database checks passed with RUN_AI_RAG and RUN_CHAT_POSTGRES enabled for the same harness. Covered dashboard authorization, linked partial profile and independent workflow, retry after timeout, owner isolation, cancellation and ledger reconciliation. The first run exposed string totals from PostgreSQL sums. Explicit bigint casts now preserve numeric results. [Reconciliation details](MONITORING.md#reconciliation).
- Initial browser test exposed a trace focus change to another specialist. The server now resolves current workflow ownership and project before returning correlated data. Final `RUN_AI_WEB=1 bash scripts/check-ai-rag.sh` with the Phase 09 overrides built and passed all 39 tests, including the Phase 14 dashboard, seven monitoring surfaces and denied export with stale records cleared. Vite bundle and module directive warnings remain. Ruff, TypeScript, Prettier, local links and whitespace passed.

## Phase 16 verification

2026-12-29 · Working tree based on `508f7bd`. [Private staging](REVIEW_AND_VERIFICATION.md#private-staging) reuses the Git approval and audit tables. Disabled by default. Only a verified reply-v1 change can be staged. No branch moves, commits or pushes.

- Phase 12 BROWSER_TEST_IMAGE with `bash scripts/check-browser-jobs.sh tests.test_ai_browser tests.test_ai_suites` passed 13 tests. Focused rerun of tests.test_ai_suites.Jobs.test_staging passed after tightening the lost-response test to require HTTP 503 on database loss. Tested disabled deployment, non-approver, rejection, expiry, protected branch, altered input, revoked writer, stale branch/index and concurrent replay. Approval and event key `7cafcbd2-cba3-4e45-bad0-5b1c4a39eab8` recorded proposed, dispatching, replay, verified, replay. Reconciliation observed tree `88e5ce8ba47381551b2900e71e9c949002446d31` once. Only apps/reply.mjs changed from unconditional trim to the verified string guard. Conditional private ref deletion restored an empty staging namespace and clean checkout.
- `bash scripts/check-ai-chat.sh` passed upgrade and 63 regressions with the optional .NET catalog skipped. `bash scripts/check-ai-rag.sh` passed 80. `bash scripts/check-ai-storage.sh` passed recreation. `docker build -t bmf-react-check:phase16 .` and `bash scripts/check-ai-release.sh bmf-react-check:phase16` passed non-root smoke, backup, restore, replay and metrics.
- With Phase 09 Chromium overrides, `RUN_AI_WEB=1 bash scripts/check-ai-rag.sh` built and passed 39 tests. The additional focused staging case passed using intercepted browser responses. Real Git writes were tested separately in a disposable repository. TypeScript, Ruff, Prettier, whitespace and local links passed. Vite warnings remain.

## Phase 17 verification

2026-12-29 · Working tree based on `508f7bd`. **Blocked**. [Release evidence, thresholds and recovery](RELEASE.md). The Evaluations tab uses existing PostgreSQL run tables with suite separation and administrator checks. Production access and deployment are unchanged.

- `.venv/bin/python -m services.ai_agent.web_release` passed 300 distinct component cases with two observations per case. [Recorded results](contract-results.json). Exit 1 as required without an independently pinned live benchmark and verified grades. The public 60-case partition is a regression check only. No paid inference. Unseen BMF accuracy, actual cost and live latency remain unknown.
- The new PostgreSQL evaluation test passed using the Phase 12 runner script with RUN_AI_RAG enabled. It covers readback, duplicate key, access revocation, other project and Git suite isolation. The first full retrieval run caught early binding of the Git evaluator that prevented the missing-suite simulation. Git now resolves its own executor on each call before using shared storage.
- `npm --prefix web audit --audit-level=high` reported zero findings. `.venv/bin/python -m pip check` passed. Trivy failed three runtime images. Detectable packages in the isolated runner passed. Obtain patched compatible builds, repeat scans and recovery checks, then supply independently graded, sealed live evidence. Do not roll out on component results alone.
- `.venv/bin/python -m unittest tests.test_web_release tests.test_ai_agent tests.test_ai_monitoring tests.test_ai_operations tests.test_ai_tools` passed 27 with the opt-in live BMF smoke test skipped. The release tests cover every numerical threshold, missing trials, duplicate call IDs, adjudication, zero denominators, tampering, dependency and safety failures and separate held-out thresholds.
- Final reruns after the Git fix passed. `RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh` passed 64 plus populated upgrade and cold rollback. `bash scripts/check-ai-rag.sh` passed 81 (47, 5, 18, 4, 7) including the failed-evaluation publication guard and text-only fallback after Git permission removal. The pinned Chat replay test confirmed one metered review and preserved checkpoint. `RUN_AI_WEB=1 bash scripts/check-ai-rag.sh` with Phase 09 browser overrides built and passed all 40 Playwright tests. Nonfatal Vite warnings remain.
- `docker build -t bmf-react-check:phase17-final .` and `bash scripts/check-ai-release.sh bmf-react-check:phase17-final` passed the final non-root backup and restore drill. The Phase 16 resource, worker cleanup and storage recreation tests exercised the same runner and storage paths. Ruff, TypeScript, Prettier, local Markdown links and whitespace checks passed.
