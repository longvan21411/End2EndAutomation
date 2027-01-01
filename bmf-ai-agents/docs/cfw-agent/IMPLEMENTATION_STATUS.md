# CFW Expert Agent implementation status

**19 of 20 accepted for development.** Isolated development verification · 2027-01-01 · base 33c51fd plus local changes.

The user approved Phase 18 for development and deferred the remaining accessibility documentation. The user accepted Phase 19 for development and deferred independent evaluation and budget evidence. Phase 20 is [blocked by a no-go decision](RELEASE.md). Deployment also requires [target reconciliation](AUDIT.md#scope-and-reproducibility) and project-owner approval.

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
| 16 | [Project lessons and corrections](phases/16.md) | Verified | [15](phases/15.md) | [Evidence](#phase-16) | 207 retrieval, 77 chat and upgrade, storage recreation, 4 focused lifecycle checks and 13 browser journeys passed | Production reviewers and expiry policy unset | Project owner to confirm before rollout. |
| 17 | [Multi-agent orchestration](phases/17.md) | Verified | [16](phases/16.md) | [Evidence](#phase-17) | 220 retrieval, 77 chat and upgrade, storage and 13 browser journeys passed | Production limits need owner approval | Verify dashboard in Phase 18. |
| 18 | [Project dashboard](phases/18.md) | Verified | [17](phases/17.md) | [Evidence](#phase-18) | 223 retrieval, 77 chat and upgrade, 15 built journeys passed | User accepted the walkthrough and deferred supporting notes | Retain the documentation gap for release review. |
| 19 | [Monitoring and evaluation](phases/19.md) | Verified | [18](phases/18.md) | [Evidence](#phase-19) | 229 retrieval, 77 chat and upgrade, 21 browser jobs, 16 built journeys passed | User deferred holdout, budgets, comparison and review | Complete the independent evaluation before release. |
| 20 | [Production readiness and recovery](phases/20.md) | Blocked | [19](phases/19.md) | [Evidence](#phase-20) | Build, storage and isolated restore passed. Runtime scans failed. | Independent decision, CFW recovery and deferred evidence outstanding | Follow the [no-go actions](RELEASE.md). |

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

## Phase 16

2027-01-01 · 00:28 UTC · Codex · 33c51fd with local changes. Phase 15 implementation and test digests matched and both trace tests passed on disposable services. SHA-256 prefixes for agents/project_lessons.py, tests/test_cfw_lessons.py and web/tests/cfw.spec.ts were df5bdfa3ebf9, 96a52bfbf2f7 and 96c352b0a492.

Migration 054 and storage/project_lessons.py keep project decisions and the approved index together. Existing specialist lessons are bound to other resources and General memory has a different audience. Added opt-in actions in project_policy.py, expert routes, project_incidents.py advice, project-lessons.tsx and integrations in project-policy, project-builds and project-incidents. Corrections require a reviewed repository incident and exact service. Independent reviewers see observations, and the owner can withdraw. API proposals may supersede a lesson from the same owner and pin. Advice follows observations and cannot change confidence. No automatic chat promotion.

[Guide commands](phases/16.md#verification-commands) on isolated Compose fixtures. Standalone 1 passed, 6 service skips covered across fixture runs. The updated check-ai-rag.sh passed 207 checks including restart and withdrawal. RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh passed 77. Storage recreation passed. After adding coverage and replacement support, the focused RAG runner passed all 4 Lifecycle tests including populated migration rollback, failed publication, expiry, conflicting advice, exact alias scope, General memory isolation, FLeaT mismatch, self-review, replay and revocation. Forced replacement failure retained the previous approved item. Ruff check and format passed.

Web build passed with bundle and directive warnings. First browser attempts failed to launch due to a missing default executable and runtime libraries. With Chromium 148 and temporary Ubuntu libraries, 13 of 13 CFW journeys passed twice. The cfw_web.py fixture and cfw.spec.ts exercised redacted submission, second-account approval, incident retrieval, withdrawal and history. Disposable stacks removed. [Rollback](phases/16.md#rollback-procedure) preserves decisions. Project owner must define production curators and expiry rules. No production migration or deployment. Next is Phase 17.

## Phase 17

2027-01-01 · Codex · 33c51fd plus local changes including Phase 16. Rechecked all four Phase 16 lifecycle cases on disposable Compose services. Python 3.12.3, Chromium 148.0.7778.96 with the Phase 16 runtime libraries. SHA-256 prefixes for project_plan.py, project_tasks.py, migration 055, test_cfw_plans.py and cfw_web.py were 8403553e9ff6, 3d05b7a89db8, 0bd76608282d, d5d23db4a850 and 832dbe8cc12e.

[Plan contract](phases/17.md#development-implementation) in agents/project_plan.py, project_policy.py, project_git.py, routes.py, workflows/graph.py and project_tasks.py. Storage in project_plans.py and migration 055. UI in project-plan.tsx and project-requirements.tsx. Registered test_cfw_plans.py in check-ai-rag.sh and extended cfw_web.py, web_fixture.py and cfw.spec.ts. No external inference, deployment or shared migrations. Synthetic limits only. The project owner must approve production delegation limits.

Initial fixture cleanup retained a session profile reference and a test expected 409 instead of the session guard’s 403 after policy revocation. Corrected both tests. The default Playwright binary was absent. The local Chromium fallback exercised the complete built journey. The test service outage is injected only in the disposable web fixture.

[Guide commands](phases/17.md#verification-commands) completed at 00:51 UTC. Standalone 2 passed, 8 service skips covered by 10/10 focused and 220/220 full retrieval checks. Chat and upgrade 77/77. Storage recreation, Ruff checks, formatting and web build passed with existing bundle and directive warnings. Built CFW 13/13 on the final run. In test_confirmation_recovery a child exited immediately after the committed receipt. A separate process resumed with the same IDs, two attempts across two tasks and zero provider usage rows. No model budget was allocated. test_cancel_race and test_fenced_lease_and_deadline fenced late writes. Cross-project, second account and mid-run policy denial, changed keys, expired replay and skipped dependencies passed. Migration rollback preserved a populated principal. Policy removal denied execution while retaining both task records. The normal chat path passed independently. Built frozen requirements journey compared case statuses, retained Git through a test outage and withheld changed baseline results. Disposable stacks removed. Next is Phase 18.

## Phase 18

2027-01-01 · Codex · 33c51fd with local changes through verified Phase 17. Python 3.12.3 and Chromium 148.0.7778.96 on disposable Compose fixtures. SHA-256 prefixes for project_workspace.py, test_cfw_workspace.py, cfw_web.py, project-workspace.tsx and cfw.spec.ts were 15edbbe01101, e2c62c6ab755, 14c34a08d449, 2c13bc4cd4f8 and f0eb0c522d99.

Added dashboard.read and a scoped expert overview in project_policy.py, project_workspace.py and routes.py. Updated agents.tsx, agents.css, api.ts, project-policy.tsx, project-workspace.tsx and focus targets on the seven native panels. Registered workspace tests in check-ai-rag.sh and extended the built web fixture. No new storage or cache. test_partition_and_policy removed dashboard access and confirmed denial while the existing source action remained configured. The other built journeys retained native navigation without the dashboard grant.

[Guide commands](phases/18.md#verification-commands) completed at 01:00 UTC. Standalone 1 passed and 2 service skips covered by 3/3 focused checks. Chat and upgrade 77/77, full retrieval 223/223, build, Ruff, formatting and whitespace checks passed. Existing bundle size and directive warnings remain. The first built run passed 14/14. Both expanded runs passed 15/15 including native account comparisons, retry, keyboard focus, 360 px reflow, an axe scan of the overview, access denial, delayed project switch, return navigation and trace JSON download. No required automated skips. Disposable stacks removed.

**Required gate open.** No human reviewer, assistive technology environment, observed focus sequence or spoken announcements supplied. The project accessibility reviewer should complete the [manual procedure](phases/18.md#human-accessibility-review), record the evidence here and resolve any blocking findings. Automated keyboard and axe results cannot establish that outcome. Stopped before Phase 19. No production access, deployment or release decision.

### Phase 18 follow-up

2027-01-01 · 01:14 UTC · Codex · 33c51fd plus local changes. Verified the Phase 17 code and fixture digests against the register. The backend overview and its fixtures were unchanged. Updated project-policy.tsx, project-workspace.tsx, project-trace.tsx, agents.css and cfw.spec.ts. Current SHA-256 prefixes for the workspace, policy UI, trace UI and browser specification are 96662dac8593, 1c969570b77a, 320091b3b828 and 412700966217.

The overview keeps keyboard focus during retry and refresh while the previous detail panels are discarded on refresh. Denial restores focus to Project policy. The lifecycle table now has a caption, scoped column headers and wrapping for long identifiers. Built Chromium 148 checks covered focus, 360 px table reflow, successful JSON export and cancellation of a delayed export on leaving the project. The original native navigation remains available without dashboard.read.

Standalone workspace 1 passed with 2 fixture skips. The focused check-ai-rag.sh run of tests.test_cfw_plans and tests.test_cfw_workspace passed 13/13 including both skips. The built CFW run passed 15/15. Build, Ruff, Prettier and git diff --check passed. Disposable stacks removed. Prior 223 retrieval and 77 chat and upgrade results apply to the unchanged backend. The [human review](phases/18.md#human-accessibility-review) remains outstanding, including the spoken feedback after retry, refresh and denial. Phase 18 remains blocked.

### Phase 18 human review update

2027-01-01 · The user reported that the human screen-reader walkthrough passed. The current workspace still matches the four Phase 18 follow-up digests. The reviewed build and fixture have yet to be confirmed. The register still needs the reviewer, review time, environment versions, observed focus order, spoken feedback and any defects. Phase 18 remains open pending these details.

### Phase 18 user approval

2027-01-01 · **Approved by the user.** The user explicitly approved the Phase 18 project dashboard after reporting that the human screen-reader walkthrough passed. Formal verification remains open for the supporting observations listed above.


### Phase 18 development acceptance

2027-01-01 · The user explicitly accepted Phase 18 and instructed development to proceed with the remaining accessibility documentation deferred. This supersedes the earlier development block. The recorded pass and automated checks stand. No additional manual observations are inferred. Preserve the outstanding documentation for independent release review.

## Phase 19

2027-01-01 · 01:35 UTC · Codex · 33c51fd with local changes through the user-approved Phase 18. The user deferred Phase 18 accessibility documentation for development. This does not establish independent release evidence.

[Implemented contract](phases/19.md#development-implementation) in agents/project_report.py, project_evaluation.py, project_policy.py, storage/project_reports.py, routes.py, config.py and cfw_evaluation.py. Added project-report.tsx to Agent Management through project-policy, agents and main. Extended check-ai-rag.sh, test_cfw_reports.py, cfw_web.py and cfw.spec.ts. SHA-256 prefixes for report, evaluation, SQL, synthetic fixture, report tests, report UI and built browser specification are ce9679acbc41, 8179ef93dc05, 1e4369c45d3b, b6763498678e, aa6ccace6d9f, 9ac5b0bc0215 and f13dec81b6fe. No new schema or copied usage totals.

[Guide commands](phases/19.md#verification-commands) on Python 3.12 and Chromium 148 with local runtime libraries and disposable PostgreSQL and Chroma. Standalone 3 passed with 3 isolated-service skips covered by 6/6 focused and 229/229 full retrieval checks. Chat and upgrade 77/77. Browser jobs 21/21. Build, Ruff, Prettier and whitespace checks passed. Existing build warnings remain. First SQL runs exposed a text versus integer profile comparison. Added explicit casts. The first browser run expected a single unavailable attempt for an offline task. The ledger recorded two including the retry. Corrected the assertion and labelled attempt outcomes. Both subsequent built runs passed 16/16, including the final comparison view.

test_activity reconciled original SQL counts and tokens including failed attempts, denied changed exports and isolated a second account and FLeaT. test_native_quality matched the authorized native report. test_evaluation exercised unapproved and other-project manifests, reviewer denial and independent feedback approval. The built personal report journey opened Flask Requests and token detail, downloaded sanitized totals and denied export after removing access. No test prompt canaries appeared in the final browser or retrieval logs. Reverting report grants hid the report and left the original workflow intact. Disposable services removed.

**Development evidence only.** The offline cfw-evaluation-v1 example intentionally returned exit 1. It has two terminology cases, one missing baseline observation and one failed synthetic safety check. The other eleven cohorts are empty. It tests scoring behavior and cannot establish candidate quality. No independently labelled holdout, approved performance and cost budgets, frozen release pair or independent manual review record was available. No live model, performance certification, signed decision or deployment. The evaluation owner and independent reviewer must supply the reviewed labels and evidence, approve workload and thresholds, run the paired comparison and resolve any regressions. This initially held Phase 20.

**Development acceptance · 2027-01-01.** The user accepted Phase 19 as done for development and deferred the independent holdout, approved cost and performance budgets, paired measurements and independent review. Rechecked all seven hashes above before starting Phase 20. These items remain required for release.

## Phase 20

2027-01-01 · 01:39–01:42 UTC · Codex · Python 3.12.3 · [Candidate, scope, limitations and owners](RELEASE.md). Rechecked Phase 19 hashes and used its chat, upgrade, retrieval, browser jobs and built CFW results as development evidence. These suites were not repeated on the restored image.

Ran the [guide](phases/20.md#verification-commands) storage, build, release, discovery and compliance commands. Storage recreation and the two-project General restore passed. SHA-256 prefixes for check-ai-release.sh and release_fixture.py are 71c3f95d37e2 and 1099d47edf7b. Initial sandbox restrictions blocked smoke and scanner access. With required access, compliance passed and discovery ran 397 tests, 197 passed and 200 skipped. Four new release preflight tests passed, including incomplete evidence, failure classification, budget boundaries and a single failing cohort. The Phase 19 example alone correctly returned exit 1. Ruff passed.

**NO-GO.** All three local runtime images failed the high and critical scan gate. The release owner must keep rollout paused until [remediation and independent evidence](RELEASE.md#evidence-and-next-checks) are complete. No deployment or change to shared services.
