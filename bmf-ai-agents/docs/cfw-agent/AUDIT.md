# CFW Phase 01 baseline audit

2026-12-31 · Reviewer Codex · [Guide](phases/01.md) · [Register](IMPLEMENTATION_STATUS.md)

**Decision — proceed with isolated Phase 02 design and implementation when requested. Hold deployment.** The existing selectable CFW profile can enforce evidence-only answers. It has zero assigned documents locally. The running stack differs from the audited source. No evidence establishes production configuration, authorized project facts or release readiness.

## Scope and reproducibility

Source revision `5eddcdf697a5ecbafc04513ac8fdc3be5a1c450b`. Initial working changes comprised AGENTS.md and the untracked CFW planning directory. Only AUDIT.md and IMPLEMENTATION_STATUS.md changed during this audit. The permitted observation target was the existing local Compose AI profile. HTTP checks used isolated synthetic accounts. No live account impersonation, inference, uploads to shared services or deployment changes.

| Classification | Observation | Consequence |
|---|---|---|
| Existing | Compose reported healthy API, catalog, PostgreSQL 16.16 and Chroma image tag 1.5.9. In a read-only transaction the API directory returned three profiles. Explicit configuration was absent. An independent count found zero stored CFW rows in ai_user_agents. | Enabled built-in cfw, revision 0, no subject allowlist, zero assignments. This does not establish anonymous access or any particular account's rights. |
| Existing | Planner route, reviewer verify, response compose, research knowledge and repository. All four role versions were 1. The checkout and local profile configuration SHA-256 matched at `231957d2c6ff9784614275b76470c019ed9d7211dd1153b29d1dc015b36bd3cf`. | No specialist, write or tool grants. Repository means indexed evidence. Neither source has accessible assignments. |
| Partial | Local ai_migrations reported 17 entries through 017. Checkout migrations reach 048. The first attempt to query effective_skills raised AttributeError. Read-only reinspection confirmed the helper is absent and describe lacks the allowed parameter. Management and registry module SHA-256 prefixes were 8a6a7a0e and 021072a8 locally versus 1e1a37a5 and 399bfdbe in the checkout. | Matching profile hashes do not prove release parity. Operations must identify the running build, rehearse upgrades and rollback on a copy, then repeat both account views on an authorized matching deployment. Never assume a shared database can be upgraded safely. |
| Unknown | No individual deployed HTTP session or production target was supplied. Actual account grants, rendered browser state, live BMF and production storage remain unverified. | Use the synthetic comparison below for source behavior only. The project owner must confirm pilot subjects, authority, export rules and approved inputs. |

Recheck with `docker compose --profile ai ps` and the API's load_config and database.connect. Set the transaction read only before querying. Compare management.directory against the count of CFW rows and aggregate migration count and maximum prefix. Record only aggregate results, profile metadata and hashes. Do not dump configuration or session rows.

## Selector to response

1. [Registry](../../../services/ai_agent/agents/registry.py) constructs General plus CFW and FLeaT by default. A nonempty JSON string replaces the project list. Direct inspection of configured(None) returned all three and configured("[]") returned General alone. [Directory](../../../services/ai_agent/storage/management.py) merges active stored versions by ID. General is protected, explicit matching profiles win, and stored IDs absent from the explicit list can still appear. An empty list does not disable stored profiles.
2. [Main](../../../web/src/main.tsx) binds the selected ID at session creation. [Chat](../../../web/src/chat.tsx) uses available_sources. [Management details](../../../web/src/system-detail.tsx) uses effective_skills. In the checkout, disabled or excluded profiles cannot start sessions. Repository permission removes or retains repository research, and account policy filters tool/API grants. A permitted non-reader keeps the three core operations and knowledge. A reader adds repository. Both still require accessible documents. Management exposes editable revision metadata only for eligible administrators.
3. [Routes](../../../services/ai_agent/routes.py) recheck owner, availability and pinned session compatibility on subsequent turns. The project policy disallows bypassing retrieval. Lookup returns no matches for the default empty CFW assignment. With assignments, [retrieval](../../../services/ai_agent/rag/retrieve.py) receives owner, repository permission and the document ID set. [Decision](../../../services/ai_agent/rag/decision.py) and [workflow](../../../services/ai_agent/workflows/graph.py) carry evidence through review and composition. The empty case returned insufficient evidence without calling the model factory.
4. Synthetic GET requests to both `/api/ai-agent/agents` and `/api/ai-agent/agents/management` agreed on knowledge for the authorized owner and no available sources for the second subject. Only the assigned accessible document was cited. A separate subject restriction denied session creation and a changed profile denied reuse of an old session. These are API and source observations. Browser rendering remains untested.

## Capability map

Paths below are relative to [the AI service](../../../services/ai_agent/) unless marked otherwise. Proposed phases belong to the [CFW plan](IMPLEMENTATION_PLAN.md). Partial denotes reusable platform behavior with missing CFW integration.

| Capability | Status and source | Gap and required dependency | Phase |
|---|---|---|---|
| Project knowledge and terms | Partial · agents/registry.py, rag/retrieve.py | Obtain approved corpus, owners and glossary scoped by policy | 02–04 |
| Business and system requirements | Partial · agents/requirement_workspace.py | Bind approved baselines to project and release | 07 |
| Architecture | Missing CFW map · rag/retrieve.py | Source component inventory and versioned decisions | 05 |
| Code navigation | Partial · git/browse.py | Authorize paths and pin symbols to snapshots | 08 |
| Git history | Partial · git/browse.py | Confirm repository mapping, refs and read grants | 06 |
| APIs | Partial · agents/web_graph.py | Compare authoritative contracts against pinned routes | 09 |
| Frontend and backend | Partial · agents/web_graph.py | Join client and server evidence at one build | 10 |
| UI and accessibility | Partial · runner/ui_workspace.py | Approve inspection targets and manual evidence | 10 |
| Build and deployment | Missing CFW lineage · git/browse.py | Link approved CI artifacts to commits and environments | 11 |
| Test strategy and cases | Partial · agents/requirement_traceability.py | Obtain test plans and versioned execution reports | 12 |
| Incident investigation | Missing CFW timeline · workflows/graph.py | Correlate sanitized incidents and deployment records | 13 |
| Change impact | Partial · git/impact.py | Validate dependency edges and uncertainty | 14 |
| Requirement to code to test | Partial · agents/requirement_traceability.py | Verify cross-system identifiers and coverage edges | 15 |
| Approved lessons | Partial · agents/web_memory.py | Require project approvers, expiry and withdrawal | 16 |
| Collaboration | Partial · agents/domains.py, agents/requirement_handoffs.py | Add explicit consent, budgets, cancellation and safe joins | 17 |
| Recommendations | Partial · workflows/graph.py | Validate claims against authorized revisions and distinguish hypotheses | 03, 13–17 |
| Dashboard | Missing project view · web/src/agents.tsx at root | Filter project metrics and drill-down by permission | 18 |
| Monitoring and reporting | Partial · routes.py, web/src/tokens.tsx at root | Reconcile original usage and trace IDs across child work | 19 |
| Continuous evaluation | Missing CFW benchmark · tests/test_ai_domains.py at root | Obtain independently labeled holdouts and budgets | 19 |
| Production readiness | Unknown · [release gates](EVALUATION.md) | Resolve deployment drift, prove recovery and obtain sign-off | 20 |

## Upstream dependencies

Rechecked the specialist registers on the audited revision. [Git](../git-agent/IMPLEMENTATION_STATUS.md) reports 16/17 with three runtime image gate failures. [React Node](../react-node-agent/IMPLEMENTATION_STATUS.md) reports 16/17 with image and independent live grading blockers. [UI/UX](../ui-ux-agent/IMPLEMENTATION_STATUS.md) reports 13/17 with live inspection and screen-reader work deferred. [Requirement](../requirement-agent/IMPLEMENTATION_STATUS.md) reports 19/20 with independent validation and accessibility outstanding. Keep optional adapters off until each consumed operation has current approval and evidence. These historical reports do not establish current vulnerability or release status.

## Verification and rollback

From the repository root, `git status --short` and `git rev-parse HEAD` established the baseline. Fixture source digest from `sha256sum tests/test_ai_{chat,domains,team,rag}.py README.md | sha256sum` was `85b00f6d41a77115a19875f526cb880bc291ea45df16210a60bf9df5753599b9`.

- `.venv/bin/python -m unittest tests.test_ai_domains tests.test_ai_team` ran 33 cases, 19 passed, 14 service-dependent skips, zero failures.
- Used the disposable setup, migration and cleanup from [check-ai-rag.sh](../../../scripts/check-ai-rag.sh) lines 4 through the first migration, from the repository root. Initial setup included the script directory change and failed Python lookup before testing. Retried from root. Run the following groups only inside those isolated fixtures with random ports and temporary storage.

```bash
RUN_AI_RAG=1 RUN_CHAT_POSTGRES=1 .venv/bin/python -m unittest -v \
  tests.test_ai_chat.PostgresTests.test_agent_boundaries \
  tests.test_ai_chat.PostgresTests.test_manage_agents \
  tests.test_ai_chat.PostgresTests.test_agent_versions \
  tests.test_ai_domains tests.test_ai_rag.Integration.test_project_sources \
  tests.test_ai_rag.Integration.test_git_inventory
.venv/bin/python -m services.ai_agent.index_repository README.md
RUN_AI_RAG=1 .venv/bin/python -m unittest -v tests.test_ai_team

# Start a fresh disposable fixture before this group.
RUN_AI_RAG=1 RUN_CHAT_POSTGRES=1 .venv/bin/python -m unittest \
  tests.test_ai_chat.PostgresTests.test_git_profile_access \
  tests.test_ai_chat.PostgresTests.test_managed_revisions \
  tests.test_ai_rag.Integration.test_git_lessons
```

Groups passed 30, 8 and 3 cases respectively, zero failures and zero skips. These 41 checks include the initial modules. Grant filtering was tested on synthetic managed profiles. With Git explicitly enabled in a fixture, an approved CFW lesson was absent from FLeaT and from the unauthorized subject. This covers the lesson boundary only. Repeat cross-project checks for each future adapter.

Both disposable stacks removed their containers, networks and volumes on exit. No shared migration, application edit or rollback was required. Retain this dated audit. Recheck the baseline before Phase 02 if the revision or target changes.
