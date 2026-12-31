# CFW Expert Agent implementation status

**15 of 20 verified.** Isolated development verification · 2026-12-31 · base 5eddcdf plus local changes.

Next action — [Phase 16](phases/16.md) on isolated fixtures. Deployment remains on hold pending [target reconciliation](AUDIT.md#scope-and-reproducibility) and project-owner approval.

| Phase | Phase name | Status | Dependencies | Implementation evidence | Verification results | Outstanding issues | Next action |
|---|---|---|---|---|---|---|---|
| 01 | [Baseline audit](phases/01.md) | Verified | None | [Audit and capability map](AUDIT.md) | [41 checks passed](AUDIT.md#verification-and-rollback), no remaining skips | Local API differs from checkout, schema 017 vs 048, zero assignments, production unknown | Recheck the target before rollout and proceed to isolated Phase 02. |
| 02 | [Project identity and governance](phases/02.md) | Verified | [01](phases/01.md) | [Policy and session checks](#phase-02) | 73 Python + storage + browser passed | Pilot subjects and owner unknown | Obtain approved inputs before rollout. |
| 03 | [Knowledge intake and retrieval](phases/03.md) | Verified | [02](phases/02.md) | [Reviewed assignments](#phase-03) | 172 retrieval tests + storage + 2 browser passed | No approved CFW source set | Confirm authority and deployment roles. |
| 04 | [Terminology and domain model](phases/04.md) | Verified | [03](phases/03.md) | [Glossary and domain selection](#phase-04) | 174 retrieval tests + storage + 3 browser passed | No authoritative project terminology | Confirm approved glossary. |
| 05 | [Architecture and components](phases/05.md) | Verified | [04](phases/04.md) | [Component maps and source links](#phase-05) | 178 retrieval tests + storage + 4 browser passed | No approved CFW architecture inventory | Confirm component owners and Git mapping. |
| 06 | [Git repository and history](phases/06.md) | Verified | [05](phases/05.md) | [Git evidence](#phase-06) | 76 chat/upgrade, 179 retrieval, 5 browser passed | Production assignments unknown | Confirm approved project refs. |
| 07 | [Requirements intelligence](phases/07.md) | Verified | [06](phases/06.md) | [Requirement evidence](#phase-07) | 77 chat/upgrade, 182 retrieval, 6 browser passed | Production baseline and reviewer roster unconfirmed | Confirm approved profile and baseline. |
| 08 | [Source navigation and explanation](phases/08.md) | Verified | [07](phases/07.md) | [Static source navigation](#phase-08) | 184 retrieval + 7 browser passed | Runtime dispatch and signature-only overloads unresolved | Maintainers to validate target language coverage. |
| 09 | [API and interface intelligence](phases/09.md) | Verified | [08](phases/08.md) | [API contracts](#phase-09) | 77 chat/upgrade, 188 retrieval, 8 browser passed | Actual contract editions and builds unconfirmed | Project owner to approve normalized operations and repository refs. |
| 10 | [Frontend, backend and UI evidence](phases/10.md) | Verified | [09](phases/09.md) | [Journey evidence](#phase-10) | 190 retrieval, 21 browser jobs, 9 CFW journeys passed | Approved UI targets unknown | Confirm real builds and inspection permissions. |
| 11 | [Build, deployment and CI/CD](phases/11.md) | Verified | [10](phases/10.md) | [Evidence](#phase-11) | 77 chat and upgrade, storage recreation, 3 build checks and 10 browser journeys passed | Build provenance source unconfirmed | Confirm production inputs before rollout. |
| 12 | [Testing and verification intelligence](phases/12.md) | Verified | [11](phases/11.md) | [Evidence](#phase-12) | 21 worker checks, 10 browser journeys and 9 focused regression tests passed | Case and environment mapping absent | Confirm production inputs before rollout. |
| 13 | [Incident investigation](phases/13.md) | Verified | [12](phases/12.md) | [Evidence](#phase-13) | 198 retrieval, 77 chat and upgrade, 11 browser journeys passed | Permitted incident evidence unknown | Confirm production inputs before rollout. |
| 14 | [Change impact and recommendations](phases/14.md) | Verified | [13](phases/13.md) | [Evidence](#phase-14) | 201 retrieval and 12 browser journeys passed | No reviewed impact fixture | Confirm production inputs before rollout. |
| 15 | [End-to-end traceability](phases/15.md) | Verified | [14](phases/14.md) | [Evidence](#phase-15) | 203 retrieval, 77 chat and upgrade, storage recreation and 12 browser journeys passed | Cross-domain relationship policy pending | Confirm production inputs before rollout. |
| 16 | [Project lessons and corrections](phases/16.md) | Pending | [15](phases/15.md) | — | Not run | Lesson reviewers and expiry unset | Verify 15, then turn reviewed corrections into reusable, scoped guidance with expiry. |
| 17 | [Multi-agent orchestration](phases/17.md) | Pending | [16](phases/16.md) | — | Not run | Delegation limits need approval | Verify 16, then coordinate authorized specialists for a single explicit project question. |
| 18 | [Project dashboard](phases/18.md) | Pending | [17](phases/17.md) | — | Not run | Manual reviewer and environment pending | Verify 17, then give authorized users a single accessible entry to CFW work. |
| 19 | [Monitoring and evaluation](phases/19.md) | Pending | [18](phases/18.md) | — | Not run | Holdout and workload budgets missing | Verify 18, then measure evidence quality, cost, activity, performance and regressions on a frozen candidate. |
| 20 | [Production readiness and recovery](phases/20.md) | Pending | [19](phases/19.md) | — | Not run | Independent decision and recovery proof required | Verify 19, then make a release decision for an immutable CFW build and authorized scope. |

## Evidence rules

Use Pending, In progress, Blocked and Verified. Verify only after all mandatory acceptance checks pass. Keep a dated record for every attempt. Reopen a phase and reassess descendants when a change invalidates earlier evidence. Never use a prior specialist verification as proof of CFW completion.

For each entry record phase, date, reviewer, repository revision and working changes, configuration and fixture digests, prerequisite check, changed behavior, test commands, environment, pass/fail/skip counts, acceptance evidence, rollback observations, remaining risks, responsible owner and next step. Update the summary and link the row to the entry. Keep credentials, source content, private paths and raw prompts out of evidence.

## Planning record

2026-12-31 · [Existing capabilities and gaps](README.md#baseline-and-gaps) mapped to the [phase plan](IMPLEMENTATION_PLAN.md). Code and guide inspection only. No CFW application phase has started.

## Phase 02

2026-12-31 · Codex · base 5eddcdf plus working tree · predecessor checked. Disposable Compose databases and synthetic accounts. No shared deployment changes.

[Policy contract](phases/02.md#implemented-contract) implemented in agents/project_policy.py, routes.py, storage/agent_versions.py, migration 049 and web/src/project-policy.tsx. Default profile digest remains as audited. Migration SHA-256 prefix 1a3ee2005fa4. Fixture digest 9cc7fc3dc28e from sha256sum of test_cfw_policy.py, web_fixture.py and cfw.spec.ts (repository-relative paths, hashed again).

Ran the [guide commands](phases/02.md#verification-commands). Standalone 1 passed, 2 database skips covered in chat. Initial migration failed on an implicit foreign key, fixed with explicit composite columns. Final chat run passed 72 and populated upgrade/cold snapshot 1, zero skips or failures. Storage survived recreation. Built UI passed 1 Chromium test with a separate reviewer. Ruff and Prettier passed. Race yielded one activation, replay was safe, revocation blocked delivery and history, and reviewed disable restored ordinary behavior in a new session. FLeaT and General remained available. Project owner must confirm deployment roles.

## Phase 03

2026-12-31 · Codex · base 5eddcdf plus working tree · predecessor checked. Disposable Compose databases and synthetic accounts. No shared deployment changes.

[Knowledge contract](phases/03.md#implemented-contract) added migration 050, rag/project_knowledge.py, local excerpt handling in decision.py, project session checks and the Agent Management evidence panel. SHA-256 prefixes for migration, module and test_cfw_knowledge.py were c5b6d8c3247e, 587301fa4b56 and 6c6ebf55dc3c.

Ran the [guide commands](phases/03.md#verification-commands) on Python 3.12.3 and Chroma 1.5.9. The first fixture incorrectly expected 201 for replacement. Corrected to the native 200. Standalone 1 passed, 4 database skips, covered by the full retrieval harness including restart. 172 passed across 24 groups, no remaining failures or skips. Repeated all 5 focused tests after strengthening the identical filename and dual-owner canary test and preserving semantic matches beyond the lexical scan window. Failed staging retained the old pin, replacement needed fresh review, interrupted withdrawal prevented delivery and restart did not resurrect it. Storage recreation passed. Built Chromium journeys passed 2. Synthetic fixtures removed. Source publication and retirement use the reviewed API. Restoring earlier content requires a new reviewed version.

## Phase 04

2026-12-31 · Codex · base 5eddcdf plus working tree · predecessor checked. Disposable Compose databases and synthetic accounts. No shared deployment changes.

[Term contract](phases/04.md#implemented-contract) added migration 051, agents/project_terms.py, shared canonicalization in requirement_profile.py and the project-terms panel. SHA-256 prefixes for migration, module and test_cfw_terms.py were c0a96dda0959, cc6b0307be1f and 38dcbe497b58.

Ran the [guide commands](phases/04.md#verification-commands). Standalone 1 passed and 2 database skips, final isolated module 3 passed, including the added rollback and delivery-time revocation case. Python 3.12.3 retrieval regression passed 174 in 24 groups, no failures or skips. Storage recreation passed. Chromium passed 3 including domain selection and scoped evidence search. No native grant changes. An approved earlier alias set was restored as revision 3, disabled lookup denied and source withdrawal invalidated resolution. Fixture services removed. The maintainer must verify real definitions and units.

## Phase 05

2026-12-31 · Codex · base 5eddcdf plus working tree · predecessor checked. Disposable Compose databases and synthetic accounts. No shared deployment changes.

[Component contract](phases/05.md#implemented-contract) added migration 052, agents/project_architecture.py, storage/project_architecture.py and the component view. SHA-256 prefixes were f1bbb97e7082 for the migration, 56365bae1b28 and b8fd6ee19268 for the modules, 1f168b405455 for test_cfw_architecture.py and ce8db3339ce5 for web/tests/cfw.spec.ts.

Ran the [guide commands](phases/05.md#verification-commands) on 2026-12-31, approximately 06:57–07:03 Asia/Bangkok. Standalone 1 passed with 2 database skips covered by the disposable harness. Python 3.12.3 retrieval suite passed 178 across 24 groups including restart and the four-phase source boundary cases. Final chat and upgrade run passed 72 + 1. No failures or skips in those harnesses. PostgreSQL and Chroma survived service recreation. Built Chromium passed 4 journeys, including keyboard traversal and source focus. test_decisions restored a prior map as revision 3 and denied stale delivery during withdrawal. test_disagreement_and_project_scope verified conflict visibility and project isolation. All disposable stacks cleaned up.

Final repository discovery initially failed the loopback smoke and OSV checks under sandbox restrictions. Rerun with the required access passed 172 with 166 skipped of 338. Ruff, Prettier, shell syntax and whitespace checks passed. No live project data, real owner sign-off, external model evaluation or shared migrations. Operations must reconcile the audited deployment with the target build and rehearse migrations 049–052 before any activation.

## Phase 06

2026-12-31 · Codex · base 5eddcdf plus local changes. Predecessor checked. Disposable Compose databases and synthetic accounts. No shared deployment changes.

[Git contract](phases/06.md#implemented-contract) added agents/project_git.py, repository.read policy, route, Agent Management panel and fixtures. SHA-256 prefixes b57a523af280 (adapter) and 4c7a1b674ec3 (test_cfw_git.py). No schema or built-in grant change.

Ran the [guide commands](phases/06.md#verification-commands). Standalone 1 passed, 4 service-dependent skips covered by 5 focused integration checks including additional mid-read movement and cross-project tests. Native Git history and rename endpoints matched direct local reads. A moved ref, stale index and revoked access blocked delivery. Reviewed disable denied the operation, repository HEAD and worktree were unchanged by reads. Chat with MCP passed 75 plus 1 upgrade. Retrieval passed 179 in 24 groups. Built browser suite passed 5 including native history, project switch and restricted replay. No remaining required skips. Fixtures removed. Maintainers must approve real mappings before rollout.

## Phase 07

2026-12-31 · Codex · base 5eddcdf plus local changes. Predecessor checked. Disposable Compose databases and synthetic accounts. No shared deployment changes.

[Requirement contract](phases/07.md#implemented-contract) added project_requirements.py, requirements.read in project_policy.py, expert routes, project-requirements.tsx, project-policy.tsx and RAG runner coverage. SHA-256 prefixes 43616e850fc9 (adapter), 757fa984969b (policy), 664d820febbd (test_cfw_requirements.py), 1a388535eb38 (cfw.spec.ts). No schema or default permission change.

2026-12-31 10:03–10:06 UTC final checks, Python 3.12.3, Node 24.22.2, Playwright 1.66.1 with headless Chromium. [Guide commands](phases/07.md#verification-commands) passed. Standalone 2 passed, 1 database skip covered by 3 focused checks and the full 182-test retrieval run in 25 groups. RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh passed 76 plus 1 upgrade. Web build and 6 CFW journeys passed. Ruff, Prettier and diff checks passed. Earlier attempts corrected the FLeaT fixture version, session cleanup, TypeScript selection guard and test literal lint. No unresolved failures or mandatory skips.

Projection.test_frozen_review (sample req-23e635e2992c4867) matched native decisions. Author and reviewer verified separate links. Only the author saw newer wording. Revocation during projection blocked delivery, stale revisions failed, and chat exposed neither version and made no BMF call. Reviewed disable denied reads, re-enabling restored identical evidence. Disposable volumes removed. Project owner must confirm actual baseline, stakeholders and grants before rollout.

## Phase 08

2026-12-31 · Codex · base 5eddcdf plus local changes. Predecessor checked. Disposable Compose databases and synthetic accounts. No shared deployment changes.

[Source contract](phases/08.md#implemented-contract) added project_code.py, code.read, expert route, project-code.tsx, project-git.tsx and disposable Git and browser fixtures. SHA-256 prefixes f5c97d216b75 (resolver), ae9981047056 (policy), ec585d24ac69 (test_cfw_code.py), 09d2bea58665 (cfw.spec.ts). Phase 07 digests matched and its 3 focused checks passed.

10:46–10:53 UTC, Python 3.12, Chromium. Ran the [guide commands](phases/08.md#verification-commands). Standalone 1 pass and 1 service skip covered by both focused checks and 184 retrieval tests across 26 groups. Build and 7 browser journeys passed. Ruff, Prettier and diff checks passed. Earlier attempts exposed TypeScript signature omissions and a snapshot carrying extra response fields. Added an explicit coverage warning, tested indexed C# overloads and separated the reusable pin. No mandatory skips.

Navigation.test_pinned (req-d48c355f053145fd) checked direct committed lines, duplicate names, bounded cycles, foreign projects, mid-read revocation, ref movement and reviewed disable/re-enable. Native Git reads retained a current index. Browser selected one of two definitions, read its consumer and showed a design discrepancy. No shared grants, migration or model calls. Temporary stacks removed.

## Phase 09

2026-12-31 · Codex · base 5eddcdf plus local changes. Predecessor checked. Disposable Compose databases and synthetic accounts. No shared deployment changes.

[Interface contract](phases/09.md#implemented-contract) added project_interfaces.py, interfaces.read, expert route, project-interfaces.tsx, policy panel and browser fixtures. The shared web_graph and api_contract analyzers return mounted routes only when requested by the adapter. SHA-256 prefixes 4d5159d2595a (service), 295e11224ca9 (policy), 9ed32afda8b6 (test_cfw_interfaces.py), f809723ce2f6 (cfw.spec.ts).

10:53–11:02 UTC, Python 3.12 and Chromium. [Guide commands](phases/09.md#verification-commands) passed. Standalone 3 passed, 1 service skip covered by 4 focused checks and 188 retrieval tests across 27 groups. WebGraph passed 19 focused checks. Chat with MCP passed 76 plus 1 upgrade. Production web build and 8 browser journeys passed. Ruff, Prettier, shell syntax, diff and local file links passed. Initial Unicode route pattern exceeded the validator size limit and was narrowed to the native route alphabet. An exact browser label timed out and was corrected to the accessible combobox role. No remaining mandatory skips.

Contracts.test_revisions (req-167d249bcf294527) identified a missing response field, cleared the discrepancy at a second commit and refused the old pin. Browser opened committed caller and handler lines. Git revocation removed implementation data, document withdrawal denied delivery, reviewed disable preserved Git reads and reactivation restored the comparison. No HTTP probes, BMF calls, migrations or shared changes. Temporary stacks removed. Static analysis covers normalized top-level fields and supported browser and Express code. Project owner must approve real editions and build mappings before rollout.

## Phase 10

2026-12-31 · Codex · base 5eddcdf plus local changes. Predecessor checked. Disposable Compose databases and synthetic accounts. No shared deployment changes.

[Journey contract](phases/10.md#implemented-contract) added project_experience.py, experience.read, routes, project-experience.tsx and project-git.tsx. Registered test_cfw_experience.py and added disposable web fixtures. SHA-256 prefixes 22b1f05a08ef (adapter), 19bb7f5378f3 (policy), d4207fb9b465 (test), adb1e6fe5b5f (cfw.spec.ts). Phase 09 digests matched and all four focused checks passed.

11:28–11:37 UTC. Ran the [guide commands](phases/10.md#verification-commands) using Python 3.12 and Chromium 148. Standalone 1 passed, 1 fixture skip covered by 2 focused tests and 190 retrieval tests across 28 groups. First worker image inherited restrictive file permissions. Rebuilt with umask 022 and all 21 browser jobs passed. Replaced a fixture deployment override with an isolated managed profile to preserve prior tests. Build and all 9 CFW browser journeys passed. Ruff, Prettier and whitespace passed. No remaining mandatory skips.

Experience.test_read (req-971f82efb6dc4571) verified stale commits, failed observations, cross-project denial, withdrawal before delivery, expiry and disable/re-enable without starting jobs. The built journey used synthetic native inspection receipts and checked static event order, two viewport widths and a button-name failure without media. Native workers were tested separately. No manual accessibility claim or live target approval. Temporary stacks removed.

## Phase 11

2026-12-31 · 11:51 UTC · Codex · 5eddcdf with local changes. Checked predecessor. [Guide commands](phases/11.md#verification-commands) on disposable Compose services with Python 3.12 and Chromium 148. SHA-256 prefixes for project_builds.py and test_cfw_builds.py were 8e8141180d29 and 7d4f81ac32c3. Added expert route, policy action, built panel and CFW fixtures. 77 chat and upgrade, storage recreation, 3 build checks and 10 browser journeys passed. Builds.test_inventory covered two runs on one commit, revocation and disable/restore. Standalone 1 passed, 2 fixture skips covered. The retrieval harness included Phase 10 and all 3 new cases. Fixed fixture update method and used local Chromium libraries. Temporary volumes removed. No real pipeline or deployment access.

## Phase 12

2026-12-31 · 12:03 UTC · Codex · 5eddcdf with local changes. Checked predecessor. [Guide commands](phases/12.md#verification-commands) on disposable Compose services with Python 3.12 and Chromium 148. SHA-256 prefixes for project_tests.py and test_cfw_tests.py were 981f3bfe1b5e and d54a74b4c294. Added expert route, policy action, built panel and CFW fixtures. 21 worker checks, 10 browser journeys and 9 focused regression tests passed. Matrix.test_runs confirmed 0 of 2 passes, denied withdrawal and restored access. Standalone 2 passed, 1 service skip covered. Full retrieval passed 28 groups then exposed a policy fixture conflict. Corrected expected revision and reran Requirements, coverage and builds together. Real target mappings remain unconfirmed. Native receipt adapters used doubles, workers ran separately.

## Phase 13

2026-12-31 · 12:22 UTC · Codex · 5eddcdf with local changes. Checked predecessor. [Guide commands](phases/13.md#verification-commands) on disposable Compose services with Python 3.12 and Chromium 148. SHA-256 prefixes for project_incidents.py and test_cfw_incidents.py were b1fd5da0c77d and aaece28d997a. Added expert route, policy action, built panel and CFW fixtures. 198 retrieval, 77 chat and upgrade, 11 browser journeys passed. Investigation.test_timeline joined a failed owner request and excluded a FLeaT request. Withdrawal denied delivery and enable restored the timeline. Adjusted the synthetic timestamp for native trace retention. Full rerun included the Phase 12 revision fix. Both focused tests passed in isolation, covering the standalone fixture skip. Temporary volumes removed.

## Phase 14

2026-12-31 · 12:34 UTC · Codex · 5eddcdf with local changes. Checked predecessor. [Guide commands](phases/14.md#verification-commands) on disposable Compose services with Python 3.12 and Chromium 148. SHA-256 prefixes for project_impact.py and test_cfw_impact.py were 11911db53f3b and ee8ebcf69f54. Added expert route, policy action, built panel and CFW fixtures. 201 retrieval and 12 browser journeys passed. Impact.test_compare matched Git diff and verified disable, restoration, drift, FLeaT and mid-read revocation. Links.test_baseline removed a stale recommendation after editing. Standalone 1 passed, 2 skips covered by all 3 isolated checks. Temporary volumes removed.

## Phase 15

2026-12-31 · 12:46 UTC · Codex · 5eddcdf with local changes. Checked predecessor. [Guide commands](phases/15.md#verification-commands) on disposable Compose services with Python 3.12 and Chromium 148. SHA-256 prefixes for project_trace.py and test_cfw_trace.py were 81dba5ef9a87 and 803a6eed9ee3. Added expert route, policy action, built panel and CFW fixtures. 203 retrieval, 77 chat and upgrade, storage recreation and 12 browser journeys passed. Migration 053 and storage/project_edges.py add append-only links. Lifecycle.test_links checked one confirmed SQL row, independent approval, reverse traversal, stale decisions, revocation during export and 2/3 implementation, 2/3 design and 1/3 verified. Standalone 1 passed and 1 service skip covered. Both focused tests passed again after aligning filtered exports and adding reviewed withdrawal with populated edges. Browser exercised approval, stale state and JSON download. Temporary stacks removed. No production migrations or approval.
