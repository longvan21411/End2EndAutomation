# Requirement Expert Agent implementation status

**19 of 20 done.** Phase 17 has a user-approved accessibility deferral.

Next action — Complete independent validation and the deferred accessibility walkthrough before reconsidering the [Phase 20 no-go](RELEASE.md).

| Guide | Status | Evidence or blocker |
|---|---|---|
| [01 · Existing infrastructure audit](phases/01.md) | Verified | [Evidence](#phase-01) |
| [02 · Agent foundation](phases/02.md) | Verified | [Evidence](#phase-02) |
| [03 · Requirement knowledge management](phases/03.md) | Verified | [Evidence](#phase-03) |
| [04 · Project requirement profile](phases/04.md) | Verified | [Evidence](#phase-04) |
| [05 · Document ingestion](phases/05.md) | Verified | [Evidence](#phase-05) |
| [06 · Requirement extraction](phases/06.md) | Verified | [Evidence](#phase-06) |
| [07 · Requirement classification](phases/07.md) | Verified | [Evidence](#phase-07) |
| [08 · Requirement quality analysis](phases/08.md) | Verified | [Evidence](#phase-08) |
| [09 · Requirement conflict detection](phases/09.md) | Verified | [Evidence](#phase-09) |
| [10 · Requirement clarification](phases/10.md) | Verified | [Evidence](#phase-10) |
| [11 · Requirement generation and baselines](phases/11.md) | Verified | [Evidence](#phase-11) |
| [12 · User stories and acceptance criteria](phases/12.md) | Verified | [Evidence](#phase-12) |
| [13 · Requirement traceability](phases/13.md) | Verified | [Evidence](#phase-13) |
| [14 · Change and impact analysis](phases/14.md) | Verified | [Evidence](#phase-14) |
| [15 · Test case generation](phases/15.md) | Verified | [Evidence](#phase-15) |
| [16 · Implementation compliance](phases/16.md) | Verified | [Evidence](#phase-16) |
| [17 · Requirement management dashboard](phases/17.md) | Done (manual check deferred) | [Evidence and outstanding walkthrough](#phase-17) |
| [18 · Monitoring and reporting](phases/18.md) | Verified | [Evidence](#phase-18) |
| [19 · Multi-agent collaboration](phases/19.md) | Verified | [Evidence](#phase-19) |
| [20 · Evaluation and production readiness](phases/20.md) | Blocked | [No-go](#phase-20) |

## Status rules

Use Pending for untouched work, In progress for active work, Blocked for an unresolved prerequisite or missing required check and Verified only after all exit criteria pass. Reopen a phase if new evidence invalidates verification. Reassess dependent phases before continuing. Preserve earlier evidence.

## Evidence template

Append a dated section per attempt. Link the row above to the entry, update the verified count and identify the earliest incomplete phase.

- Phase, date, revision and relevant working tree changes
- Scope, implementation paths, fixture versions and prerequisites
- Commands, environment, pass/fail/skip counts and manual observations
- Exit criterion mapped to test or evidence, including authorization and regression results
- Remaining risks, blocker, owner or required action and next phase

## Evidence log

### Phase 01

2026-12-30 · Working tree based on `07642d7`. The [audit](AUDIT.md) records the starting changes and snapshot digest, dependency matrix, profile comparison, project chat walkthrough, storage boundaries and reproducible commands. The service, web, script and test digest matched before and after verification. Only audit documentation and this register changed for Phase 01.

| Command | Result |
|---|---|
| `.venv/bin/python -m unittest tests.test_ai_domains` | 12 passed, 10 PostgreSQL cases skipped in standalone mode and exercised by the chat suite below. |
| `.venv/bin/python -m unittest tests.test_ai_rag.OfflineTests` | 4 passed including invalid citation and input handling. Offline trace storage logged an unavailable database warning. |
| `RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh` | 66 passed plus one populated upgrade. Included routing, authorization, session binding, replay and metering. |
| `bash scripts/check-ai-rag.sh` | 89 passed across five groups (55, 5, 18, 4, 7). Covered assigned and unassigned documents, account isolation, CFW and FLeaT, revision visibility and restart. |

Both disposable suites exited successfully with zero failures or skips and removed their test volumes. Docker required elevated socket access. No shared migration or live BMF request was performed. No required checks remain open. The current registry has eight specialists despite the older roadmap count of seven. Phase 02 should retain the existing default grants and extend explicit role coverage.

### Phase 02

2026-12-30 · Working tree based on `07642d7`. Before editing, the service, test, web and script digest matched [Phase 01](AUDIT.md). Registered the [Requirement module](../../../services/ai_agent/agents/system/requirement.py) version 1 with the [dispatcher](../../../services/ai_agent/agents/domains.py). The existing catalog, profile snapshots, review contract, workflow and usage ledger support the new role without a migration. See [operating notes](../AGENT_GROUPS.md#requirement-review) for assignment and revocation.

- [Domain checks](../../../tests/test_ai_domains.py) cover explicit reviews, Git and UI precedence, dependency filenames, unchanged default grants, legacy binding, invalid skills and denial before retrieval or inference. [Chat checks](../../../tests/test_ai_chat.py) cover the 15 internal roles and available project skills.
- [CFW retrieval](../../../tests/test_ai_rag.py) used two synthetic documents, one assigned, and two accounts. Only the owner received the permitted citation. The path was planner → requirement → reviewer → response. Replay retained one 10-token provider entry for Requirement and no provider entry for the other account. BMF responses were simulated.
- [Browser checks](../../../web/tests/workspace.spec.ts) used the built UI and local Chromium with `RUN_AI_WEB=1` and `AI_WEB_GREP='document, cited answer|Agent tokens connects|agent selection isolates|authorized agent editing'` through `bash scripts/check-ai-rag.sh`. The first run passed three checks and exposed a stale expectation of 28 rows in the combined token view. The two providers now show 30 rows. After correcting the test and checking the Requirement details button, the build and all four checks passed.

| Command | Result |
|---|---|
| `.venv/bin/python -m unittest tests.test_ai_domains` | 14 passed. All 11 standalone PostgreSQL skips ran in the chat suite. |
| `RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh` | 69 passed plus one populated upgrade. Removing the saved grant returned 403 on the pinned session before dispatch with no further model call. |
| `bash scripts/check-ai-rag.sh` | 89 passed across five groups, including the project review and replay assertions. |

Ruff, Prettier, local link and whitespace checks passed. Disposable Docker services used the [audit setup](AUDIT.md#reproduction) and removed their volumes. No required skips or unresolved failures remain. Live provider quality was outside scope. Next is [Phase 03](phases/03.md).

### Phase 03

2026-12-30 · Working tree based on `07642d7` with the Phase 02 specialist and existing UI/UX work. Rechecked the registered role, read-only dispatch, profile binding and CFW citation tests. Added [reviewed reference reads](../../../services/ai_agent/rag/requirements.py), [API actions](../../../services/ai_agent/routes.py), [migration 042](DATA_MODEL.md#phase-03-storage) and [operating notes](KNOWLEDGE.md#phase-03-operating-guide). New grants are explicit. Existing profiles and the primary chat contract keep their prior settings.

The [synthetic fixtures](../../../tests/test_requirement_knowledge.py) assign both same-title references to both test profiles. CFW cites two votes on lines 2–3 of revision 2 after reindex and restart. FLeaT cites five votes on lines 2–3 of revision 1. The old pin, wrong project, other account, failed index, withdrawn assignment and retired reference produce no excerpts, citations or counts. A hostile template remains a quoted wording aid. Revocation during vector lookup fails closed. The tests also cover publication integrity, metadata-only replacement, stale edits and a populated migration with transactional rollback.

| Command | Result |
|---|---|
| `.venv/bin/python -m unittest tests.test_ai_domains` | 14 passed. All 11 standalone PostgreSQL skips ran in the chat suite. |
| `RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh` | 69 passed plus one populated upgrade. Includes catalog validation and Phase 02 regression coverage. |
| `bash scripts/check-ai-storage.sh` | PostgreSQL record and Chroma lookup survived service recreation. |
| `bash scripts/check-ai-rag.sh` | 95 passed across seven groups (55, 5, 5, 1, 18, 4, 7). The six Requirement checks also passed independently with the final assignment and metadata replacement assertions. |

Ruff, shell syntax, links, the documented publication example and whitespace checks passed. All integration checks used disposable services with cleanup. No required checks remain open. No shared migration or live BMF call ran. This phase supports approved Markdown and local extractive summaries. [Phase 04](phases/04.md) adds project profiles and precedence rules.

### Phase 04

2026-12-30 · Working tree based on `07642d7` with Phases 01–03 and existing UI/UX changes. Rechecked the Phase 03 grants, assignment filters, revision citations and withdrawal handling. Added [project policy validation and storage](../../../services/ai_agent/agents/requirement_profile.py), [migration 043](DATA_MODEL.md#phase-04-storage), [API and refresh instructions](KNOWLEDGE.md#phase-04-project-profiles) and session bindings. No new chat skills or default grants.

The [profile fixtures](../../../tests/test_requirement_profile.py) resolve RT to response time in milliseconds for CFW and recovery time in seconds for FLeaT. Reopening the original chat workflow after an edit reproduces its term, digest and policy revision. A new chat uses the updated definition. The tests reject cycles, conflicting units, stale writes, mismatched operation keys, invalid priorities, other-project pins and revoked stakeholder access. Concurrent edits against the same head produce one winner. A populated schema fixture exercises migration and rollback.

| Command | Result |
|---|---|
| `.venv/bin/python -m unittest tests.test_ai_domains tests.test_requirement_knowledge.Policy tests.test_requirement_profile.Validation` | 18 passed. All 11 standalone PostgreSQL skips ran in the chat suite. |
| `RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh` | 69 passed plus one populated upgrade. |
| `bash scripts/check-ai-storage.sh` | PostgreSQL and Chroma persisted across service recreation. |
| `bash scripts/check-ai-rag.sh` | 104 passed across eight groups (55, 5, 5, 1, 18, 4, 7, 9). Includes the six Phase 03 checks and nine profile checks, including scheduled revocation before inference. |

Ruff, formatting, shell syntax, the profile example, links and whitespace checks passed. All integration checks used disposable services with cleanup. No required skips or failures remain. No shared database migration or live BMF call ran. Profile resolution is local and exposed through the API. [Phase 05](phases/05.md) covers document ingestion.

### Phase 05

2026-12-30 · Working tree based on `07642d7` with Phases 01–04 and existing UI/UX work. Rechecked current stakeholder permissions, project revision checks and Phase 04 tests. Added [local parsers](../../../services/ai_agent/rag/requirement_parser.py), [source publication](../../../services/ai_agent/storage/requirement_sources.py), [migration 044](DATA_MODEL.md#phase-05-storage), [API instructions](EXTRACTION.md#phase-05-operating-guide) and cleanup recovery. Pinned defusedxml 0.7.1 alongside pypdf 7.4.2. No new chat skills or default grants.

The [synthetic fixtures](../../../tests/test_requirement_sources.py) compare a single clause across TXT, Markdown, PDF, DOCX, XLSX and JSON. They verify Unicode text, repeated page content, heading offsets, page breaks, table cells, merged ranges, escaped JSON pointers, gap reporting and stable digests. They cover malformed, protected, external, macro and high-expansion inputs. The first integration run exposed an incorrect owner keyword in deferred file cleanup. Corrected the reconciliation call and reran the failure path.

| Command | Result |
|---|---|
| `.venv/bin/python -m unittest tests.test_requirement_sources.Adapters tests.test_ai_domains tests.test_ai_rag.OfflineTests` | 23 passed. All 11 standalone PostgreSQL skips ran in the chat suite. The offline trace hook warned that its database was unavailable. |
| `RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh` | 69 passed plus one populated upgrade. |
| `bash scripts/check-ai-storage.sh` | PostgreSQL record and Chroma lookup survived service recreation. |
| `bash scripts/check-ai-rag.sh` | 115 passed across nine groups (55, 5, 5, 1, 18, 4, 7, 9, 11). Includes nine Phase 04 checks and all eleven source checks. |

All eleven Phase 05 checks also passed independently after the cleanup fix. These include retry and renamed duplicate handling, project and account isolation, grant revocation, interrupted parsing, publication rollback, deferred cleanup and a populated migration rollback fixture. Ruff, formatting, shell syntax, links and whitespace checks passed. Disposable services were removed. No required skips or failures remain. No shared migration or live inference ran. OCR, visual interpretation and formula evaluation are excluded. [Phase 06](phases/06.md) covers clause extraction.

### Phase 06

2026-12-30 · Working tree based on `07642d7` with Phases 01–05 and unrelated existing work. Rechecked source grants, pinned blocks, revision and withdrawal handling. Added the explicit `requirement_extract` skill, [local rules](../../../services/ai_agent/agents/requirement_extraction.py), [draft transactions](../../../services/ai_agent/storage/requirement_drafts.py), [migration 045](DATA_MODEL.md#phase-06-storage) and [API guide](EXTRACTION.md#phase-06-operating-guide). No default grant or automatic approvals.

The [english-modal-v1 fixtures](../../../tests/test_requirement_extraction.py) match both expected drafts and all four ordered spans. The descriptive paragraph and labeled example yield zero candidates. Both drafts retain their shared subject and trigger, appear together in review for uncertain exception scope and preserve unknowns. The second retains reconnect and cancellation wording. Across six format fixtures, TXT, Markdown, DOCX, XLSX and JSON each yield one matching obligation and PDF yields two at distinct locations. The unreadable page and formula remain gaps.

The interrupted batch rolled back and resumed at the last committed block. Retries preserved IDs, edit history and the original receipt. Tests cover stale and competing edits, source replacement, withdrawal, account and project isolation, role denial, profile replacement, mid-request grant removal and rollback of a populated upgrade. Initial standalone routing verification caught an outdated expected write-skill set. Updated the assertion and reran it.

| Command | Result |
|---|---|
| `.venv/bin/python -m unittest tests.test_requirement_extraction.Extraction tests.test_ai_domains` | 18 passed. The 11 standalone PostgreSQL skips ran in the chat suite. |
| Disposable migration and `RUN_AI_RAG=1 .venv/bin/python -m unittest tests.test_requirement_extraction` | 10 passed independently. |
| `RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh` | 69 passed plus one populated upgrade. |
| `bash scripts/check-ai-storage.sh` | PostgreSQL and Chroma persistence passed across service recreation. |
| `bash scripts/check-ai-rag.sh` | 125 passed across ten groups (55, 5, 5, 1, 18, 4, 7, 9, 11, 10), including all Phase 05 and 06 checks. |

Ruff, formatting, shell syntax, documentation links and whitespace checks passed. No required skips or failures remain. Tests used synthetic data and disposable services, which were removed. No shared migration or live inference ran. Explicit English rules can miss implied obligations or misinterpret complex sentences. The fixtures establish the phase contract only. Independent corpus evaluation remains a release task. Next is [Phase 07](phases/07.md).

### Phase 07

2026-12-30 · Working tree based on `07642d7` with Phases 01–06 and unrelated existing work. Rechecked Phase 06 extraction grants, draft history and domain routing. Added explicit `requirement_classify` and `requirement_normalize` skills, [classification and normalization rules](../../../services/ai_agent/agents/requirement_classification.py), [provenance and override storage](../../../services/ai_agent/storage/requirement_classifications.py), [migration 046](DATA_MODEL.md#phase-07-storage) and [API endpoints](../../../services/ai_agent/routes.py). No default grants or automatic approvals.

The [classification fixtures](../../../tests/test_requirement_classification.py) verify independent multi-tag scope levels and attributes, `unknown` fallback for ambiguous clauses, strict preservation of boundary operators (`lt` vs `le`, `ge`), canonical conversions (`ms`, `bytes`, `%`), `unsupported_unit` flagging, and rejection of conflicting labels (`unknown` combined with concrete labels or duplicates). Integration checks verify idempotent retries, mismatched-key 409 conflicts, manual override provenance, preservation of manual overrides when re-running classification on the same revision, stale-revision 409s, cross-account 404 isolation, missing-skill 403 denials, and populated `046_requirement_classification.sql` upgrade rollback.

| Command | Result |
|---|---|
| `.venv/bin/python -m unittest tests.test_requirement_classification.Classification tests.test_ai_domains` | 28 passed (11 standalone PostgreSQL skips covered by chat suite). |
| `RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh` | 69 passed plus populated upgrade. |
| `bash scripts/check-ai-rag.sh` | Passed all groups including `tests.test_requirement_classification` (5 passed: 3 offline, 2 integration). |

Ruff and formatting checks passed. All integration checks used disposable services with cleanup. No required skips or failures remain. Next is [Phase 08](phases/08.md).

### Phase 08

2026-12-30 · Working tree based on `07642d7` with Phases 01–07, partial Phase 08 code and unrelated existing work. Rechecked Phase 07 normalization, routing and grants. Completed the [quality API](QUALITY.md#phase-08-operating-guide), [quality-v1 rules](../../../services/ai_agent/agents/requirement_quality.py), [migration 047 and storage](DATA_MODEL.md#phase-08-storage) and [fixtures](../../../tests/test_requirement_quality.py). No default grants.

The first focused run missed the 500 ms / 0.5 seconds paraphrase. Corrected comparison of normalized constraints and wording. Rechecks identify both seeded duplicate candidates while excluding different limits, operators and units. Five seeded wording defects have spans or missing fields, explanations and corrections. The five corrected controls remain clear. No threshold was supplied for the unbounded quantity.

Repeated and partial checks retain unrelated findings and separate drafts. Tests cover original receipts, conflicting retries, dismissal attribution, peer edits, stale decisions, reviewer restrictions, revoked grants, account and project isolation and populated migration rollback.

| Command | Result |
|---|---|
| `.venv/bin/python -m unittest tests.test_requirement_quality.Quality tests.test_requirement_classification.Classification tests.test_ai_domains` | 19 passed. All 11 standalone database skips ran in the chat suite. |
| Disposable migration and `RUN_AI_RAG=1 .venv/bin/python -m unittest tests.test_requirement_quality` | 6 passed. |
| `RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh` | 69 passed plus one populated upgrade. |
| `bash scripts/check-ai-storage.sh` | PostgreSQL and Chroma persistence passed across service recreation. |
| `bash scripts/check-ai-rag.sh` | 136 passed across 12 groups, including all five Phase 07 and six Phase 08 tests. |

Ruff, formatting, shell syntax, local links and whitespace checks passed. No required failures or skips remain. Synthetic fixtures used disposable services with cleanup. No shared migration or live inference ran. English heuristics and the 500-peer scan limit constrain coverage. Independent corpus evaluation remains a release task. Next is [Phase 09](phases/09.md).

### Phase 09

2026-12-30 · Working tree based on `07642d7` with prior phases and unrelated existing work. See [rules](../../../services/ai_agent/agents/requirement_conflicts.py), [fixtures](../../../tests/test_requirement_conflicts.py) and the [record service](../../../services/ai_agent/storage/requirement_records.py).

Rechecked Phase 08 and migration 048. Disposable RUN_AI_RAG=1 unittest quality and conflicts passed 9 tests including range boundaries, modes, opposite states, possible conflicts, a three-node cycle, missing topics, truncation, replay, isolation, revocation, withdrawal and populated rollback. The [operating guide](QUALITY.md#phase-09-conflict-reports) describes English pattern and explicit dependency limits. Domain tests passed. The first chat run caught the previous catalog expectation. Updated it and reran RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh with 69 passes plus a populated upgrade. bash scripts/check-ai-storage.sh passed both persistence checks.

Ruff, formatting, shell syntax, link and whitespace checks passed. Standalone PostgreSQL skips ran in the disposable suites. No required checks remain skipped or failing. No shared migrations or live inference. Next is [Phase 10](phases/10.md).

### Phase 10

2026-12-30 · Working tree based on `07642d7` with prior phases and unrelated existing work. See [rules](../../../services/ai_agent/agents/requirement_clarifications.py), [fixtures](../../../tests/test_requirement_clarifications.py) and the [record service](../../../services/ai_agent/storage/requirement_records.py).

Rechecked the conflict and quality services. Disposable RUN_AI_RAG=1 unittest quality, conflicts and clarifications passed 11 tests. The [decision flow](QUALITY.md#phase-10-clarifications) kept a proposed user count unconfirmed, preserved rejection and deferral, and applied an explicit response time through revision 2. A separate Python process restored the answers and question states. Tests cover stale and duplicate decisions, role denial, account and project isolation and revocation. Domain tests and RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh passed (69 plus populated upgrade). Reused migration 048. Decisions on private evidence require the owning account to hold a reviewer or decision role.

Ruff, formatting, shell syntax, link and whitespace checks passed. Standalone PostgreSQL skips ran in the disposable suites. No required checks remain skipped or failing. No shared migrations or live inference. Next is [Phase 11](phases/11.md).

### Phase 11

2026-12-30 · Working tree based on `07642d7` with prior phases and unrelated existing work. See [rules](../../../services/ai_agent/agents/requirement_specifications.py), [fixtures](../../../tests/test_requirement_specifications.py) and the [record service](../../../services/ai_agent/storage/requirement_records.py).

Rechecked Phase 10 including process recovery. Disposable RUN_AI_RAG=1 unittest quality, clarifications and specifications passed 11 tests. The [review workflow](QUALITY.md#phase-11-specifications-and-baselines) reproduced frozen IDs and evidence, rejected self-approval, blocking assumptions, stale decisions and repeat freezes, rolled back after mid-freeze revocation and serialized concurrent withdrawal. A later draft edit preserved the exact baseline. Author and designated reviewer retrieved the same decision. Domain tests and RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh passed (69 plus populated upgrade). Reused migration 048. Named reviewers receive the selected packet only. Interface and exception tagging needs human review.

Ruff, formatting, shell syntax, link and whitespace checks passed. Standalone PostgreSQL skips ran in the disposable suites. No required checks remain skipped or failing. No shared migrations or live inference. Next is [Phase 12](phases/12.md).

Phase 11 follow-up during Phase 12 verification — Extended blocking checks to explicit placeholders such as a named actor with a TBD response limit. The additional refusal fixture passed in the combined 18-test run of quality, conflicts, clarifications, specifications and stories. The placeholder rule is conservative and requires human inspection of literal uses.

### Phase 12

2026-12-30 · Working tree based on `07642d7` with prior phases and unrelated existing work. See [rules](../../../services/ai_agent/agents/requirement_stories.py), [fixtures](../../../tests/test_requirement_stories.py) and the [record service](../../../services/ai_agent/storage/requirement_records.py).

Rechecked Phase 11, consolidated role-scoped workspace skill metadata and completed the [story workflow](QUALITY.md#phase-12-stories-and-criteria). Two requirements yield one story with success, failure and boundary scenarios. The fixtures check exact source wording, exceptions, strict and inclusive bounds, missing triggers, unresolved placeholders, orphan and invented criteria, isolation, replay, supersession, revocation and fresh review after edits. English heuristics require human review. Readiness does not change parent approval.

| Command | Result |
|---|---|
| Disposable RUN_AI_RAG=1 unittest for quality and Phases 09–12 | 18 passed |
| .venv/bin/python -m unittest tests.test_requirement_conflicts.Comparisons tests.test_requirement_stories.Criteria tests.test_ai_domains | 16 passed plus 11 database skips covered in chat |
| RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh | 69 passed plus populated upgrade |
| bash scripts/check-ai-rag.sh | 148 passed in 16 groups including restart, Phase 08 and all four new phases |

Reused migration 048. Disposable services were removed.

Ruff, formatting, shell syntax, link and whitespace checks passed. Standalone PostgreSQL skips ran in the disposable suites. No required checks remain skipped or failing. No shared migrations or live inference. Next is [Phase 13](phases/13.md).

### Phase 14 prerequisite

2026-12-30 · Working tree based on `07642d7`. The [Phase 14 guide](phases/14.md) requires verified [Phase 13 traceability](phases/13.md). The register shows Phase 13 pending. Searching services and tests found no Requirement linking, traceability analysis or coverage skills. The requested range starts at 14. Stopped before implementation or tests under the [range rules](MASTER_PROMPT.md). Implement and verify Phase 13 before resuming Phases 14–17.

### Phase 13

2026-12-30 · Working tree based on `07642d7` with prior phases and unrelated existing work. See [rules](../../../services/ai_agent/agents/requirement_traceability.py), [fixtures](../../../tests/test_requirement_traceability.py) and the [record service](../../../services/ai_agent/storage/requirement_records.py).

Rechecked Phase 12. The [trace API](TRACEABILITY.md#phase-13-operating-guide) passed six story and traceability checks with RUN_AI_RAG=1 on disposable services. The synthetic graph includes a shared case, an orphan, a cycle, a stale commit, no executed tests and an empty denominator. Repository revocation hid direct and reverse references and export details using a synthetic adapter. Corrected the cross-project fixture to use the destination profile revision after a 409 masked the targeted 404. Rechecked domain routing and RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh (69 plus one populated upgrade). Reused migration 048. Phase 14's prerequisite is resolved.

Ruff, formatting, shell syntax, link and whitespace checks passed. Standalone PostgreSQL skips ran in the disposable suites. No required checks remain skipped or failing. No shared migrations or live inference. Next is [Phase 14](phases/14.md).

### Phase 14

2026-12-30 · Working tree based on `07642d7` with prior phases and unrelated existing work. See [rules](../../../services/ai_agent/agents/requirement_changes.py), [fixtures](../../../tests/test_requirement_changes.py) and the [record service](../../../services/ai_agent/storage/requirement_records.py).

The earlier Phase 13 prerequisite blocker is resolved. Rechecked Phase 13 with RUN_AI_RAG=1 unittest stories, traceability and changes (8 passed). The [change flow](CHANGE_MANAGEMENT.md#phase-14-operating-guide) compared a 500 ms to 300 ms change, an equivalent conversion, a strict bound and unknown wording. Tests found direct retests and a story two hops away, bounded cycles, rejected truncated impacts and stale decisions, and rolled back an interrupted acceptance while retaining the frozen baseline. Domain checks and RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh passed (69 plus one populated upgrade). Reused migration 048. Comparisons of ambiguous natural language still require human review.

Ruff, formatting, shell syntax, link and whitespace checks passed. Standalone PostgreSQL skips ran in the disposable suites. No required checks remain skipped or failing. No shared migrations or live inference. Next is [Phase 15](phases/15.md).

### Phase 15

2026-12-30 · Working tree based on `07642d7` with prior phases and unrelated existing work. See [rules](../../../services/ai_agent/agents/requirement_cases.py), [fixtures](../../../tests/test_requirement_cases.py) and the [record service](../../../services/ai_agent/storage/requirement_records.py).

Rechecked the Phase 14 workflow and [plan lifecycle](TRACEABILITY.md#phase-15-test-plans). RUN_AI_RAG=1 unittest stories, traceability, changes and cases passed 11 tests. An inclusive 200 ms limit accepted 199 and 200 and excluded 201. The suite checked failed dependency simulation, missing oracles, duplicate detection, command and socket guards, replay, stale evidence and two planned requirements with zero verified results. Domain checks and RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh passed (69 plus populated upgrade). Reused migration 048. Cases are proposals and do not execute.

Ruff, formatting, shell syntax, link and whitespace checks passed. Standalone PostgreSQL skips ran in the disposable suites. No required checks remain skipped or failing. No shared migrations or live inference. Next is [Phase 16](phases/16.md).

### Phase 16

2026-12-30 · Working tree based on `07642d7` with prior phases and unrelated existing work. See [rules](../../../services/ai_agent/agents/requirement_compliance.py), [fixtures](../../../tests/test_requirement_compliance.py) and the [record service](../../../services/ai_agent/storage/requirement_records.py).

Rechecked Phase 15. RUN_AI_RAG=1 unittest stories and Phases 13–16 passed 13 checks including [compliance](TRACEABILITY.md#phase-16-implementation-compliance) with synthetic server inventory, source-only line references, trusted passing, failing, unavailable, mismatched, incomplete and conflicting builds, a superseded commit, revocation and decision replay. Only complete current passing evidence supported a claim. No release was authorized. Domain checks and RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh passed (69 plus populated upgrade). Reused migration 048. Production evidence still needs an operator-managed inventory and actual authorized providers.

Ruff, formatting, shell syntax, link and whitespace checks passed. Standalone PostgreSQL skips ran in the disposable suites. No required checks remain skipped or failing. No shared migrations or live inference. Next is [Phase 17](phases/17.md).

### Phase 17

2026-12-30 · Working tree based on `07642d7` with Phases 13–16 and pre-existing changes. Added the [dashboard](../../../web/src/requirement-workspace.tsx), [operating guide](WORKSPACE.md), [search and exports](../../../services/ai_agent/agents/requirement_workspace.py), [disposable contracts](../../../tests/test_requirement_workspace.py) and [built browser journey](../../../web/tests/requirements.spec.ts). Uses existing scoped records and ReportLab for PDF rendering. No new chat grants or shared migrations.

| Verification | Result |
|---|---|
| RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh | 69 passed plus one populated upgrade |
| bash scripts/check-ai-rag.sh | 160 passed across 21 groups. Fixed cleanup ordering after the revocation fixture left its source unavailable for cleanup. |
| RUN_AI_RAG=1 unittest stories and Phases 13–17 | 15 passed on the final reviewer-inbox query, including export scope, pagination, formula safety, stale revisions and revocation |
| npm run build and RUN_AI_WEB=1 RUN_REQUIREMENT_WORKSPACE=1 with AI_WEB_GREP targeting the private baseline journey | Passed in Chrome for Testing 148.0.7778.96 on Linux. Vite reported the main chunk size and lucide-react directive warnings. |
| Separate built Playwright navigation, connection restoration and reader permissions checks | 3 passed |
| Ruff, Prettier, shell syntax, whitespace and local links | Passed |

The default Playwright executable was missing. Used the available Chromium headless shell through CHROMIUM_PATH with its local shared libraries. Corrected selectors to target the workspace and accessible roles. A named reviewer initially saw an empty decision inbox after approval. Updated the scoped query and review lookup. The final two-account run passed from import through approval and freeze. It covered all four downloads, inert HTML, retained stale wording, offline retry, malformed data, denied downloads, late project responses, reload, heading focus and 360 px reflow. The axe scan of the baseline view reported zero violations. Disposable services were removed.

**2026-12-30 · Done by user direction.** The user accepted the Phase 17 dashboard for progression with the [manual walkthrough](WORKSPACE.md#manual-accessibility-walkthrough) deferred. The current built two-account browser run passed in 11 s after a transient ERR_NETWORK_CHANGED on reviewer navigation. No manual observations were supplied. Accessibility remains unverified for release.

### Phase 18

2026-12-30 · Working tree based on `07642d7`. Phase 17 accepted with the manual walkthrough deferred. Added the [read-only report](../../../services/ai_agent/agents/requirement_report.py), [dashboard](WORKSPACE.md#phase-18-reporting), scoped Flask endpoint, skill and [tests](../../../tests/test_requirement_report.py). No new ledger, migration or provider call.

The built two-account journey passed in 10.4 seconds, including selected export contents, baseline pins and partial coverage. Disposable chat, domain and initial report checks passed 44 tests. The final focused run passed six tests including workspace exports, a two-to-one baseline comparison, coverage, missing measurements, replay, expiry, interruption and revocation. One actual fixture invocation plus an unmeasured row matched the original ledger. No synthetic prompt, document wording or test token appeared in the focused access log. Ruff, TypeScript, formatting and whitespace checks passed.

Corrected an import cycle, the registered skill expectation and a test that assumed generating a packet counted as a quality analysis. Terminated the stalled test process after the import error. Its disposable services were removed and the rerun passed the affected restart group (18 tests). The extended retrieval suite continues separately. Next is Phase 19.

Extended rerun completed with 163 tests passing across 22 groups.

### Phase 19

2026-12-30 · Working tree based on `07642d7`. Rechecked Phase 18 reporting with [handoff tests](../../../tests/test_requirement_handoffs.py) and traceability. Added the [explicit evidence request](INTEGRATIONS.md#phase-19-operation) and [storage notes](DATA_MODEL.md#phases-18-and-19). Only approved evidence reads are supported. No new chat skills, provider invocations, external writes or migration.

Nine disposable PostgreSQL checks passed in 11.441 seconds with `RUN_CHAT_POSTGRES=1 RUN_AI_RAG=1` using the chat boundary fixture, reporting, traceability and handoff modules. A fresh Python worker reproduced the original receipt. Git pins matched the independent adapter read. React and design conclusions conflicted and remained visible. Missing evidence preserved the Git result. Unassigned roles, expired work, timeouts, cycles, escalation, duplicate roles, changed retries, stale pins and revocation were exercised. The fixture has no paid calls. Existing ledger IDs are referenced only. Ruff, shell and whitespace checks passed. Next is Phase 20.

### Phase 20

2026-12-30 · **No-go** for candidate `bc525b70` based on `07642d7`. See the [engineering decision, measurements, ownership and rollback procedure](RELEASE.md) and [diagnostic corpus](EVALUATION.md#diagnostic-corpus-v1). The earlier Phase 17 deferral permits implementation progress only. No independent evaluation or signature, owner-approved performance budgets, reviewed holdout or manual accessibility evidence were supplied. Development results cannot verify those gates. Phase 20 remains blocked. No deployment.

Final candidate checks passed 165 retrieval and Requirement tests, 69 chat tests plus one populated upgrade, 21 browser job tests, the built workspace journey, storage recreation, an injected migration failure rehearsal and isolated release restore. The source digest matched after testing.
