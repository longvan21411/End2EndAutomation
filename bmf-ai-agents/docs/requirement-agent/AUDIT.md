# Phase 01 infrastructure audit

30 December 2026 · [Phase guide](phases/01.md) · [Verification record](IMPLEMENTATION_STATUS.md#phase-01)

## Scope and reproducibility

Audited the working tree based on `07642d77a1d1867e6063dc4683070197f943706c`. At entry, Git listed 51 modified and 87 untracked files with individual paths expanded. These included the new planning guides, AGENTS.md, existing UI/UX work, services, web, tests, scripts, configuration examples and dependencies. A clean checkout of the commit alone does not reproduce this snapshot.

The combined SHA-256 of the tracked and nonignored untracked service, test, web and script files was `f208f7fd43376437bd696cf7e11ba0ba495add31a918595fba1d42b5d12d5ecb`. Recompute from the repository root with GNU tools using the following command.

```bash
git ls-files -com --exclude-standard -z -- services tests web scripts | sort -zu | xargs -0 sha256sum | sha256sum
```

## Dependency matrix

Paths below are relative to the repository root. The proposed role and skills are absent from this baseline.

| Boundary | Current behavior and source | Reuse decision or gap |
|---|---|---|
| Selection | [Chat](../../../web/src/main.tsx) submits agent_id and checks the returned session binding. [Agent Management](../../../web/src/agents.tsx) separates System Agents and User Agents. | Keep Requirement internal. Users select their assigned profile. |
| Labels and access | [System details](../../../web/src/system-detail.tsx) renders the catalog name plus “Agent” and compares registered, granted and effective skills. Git, React Node and UI/UX have custom panels or navigation. | Use catalog name “Requirement” for Phase 02. Defer custom navigation to Phase 17. |
| Profile policy | [Registry](../../../services/ai_agent/agents/registry.py) validates declarative grants, subject filters, document UUIDs, versions and legacy General compatibility. [Management](../../../services/ai_agent/storage/management.py) supplies source paths, dependencies, project skills and effective access. | Add an opt-in role. Preserve default grants and configuration hashes. Exercise both administrator editing and effective caller access. |
| API | [Routes](../../../services/ai_agent/routes.py) authenticate the caller. create_session, session_agent and submit_chat enforce profile, owner, session version and payload constraints. Playground sessions have a separate path. | Reuse authenticated ownership and version checks. New resource actions need independent project, document and operation checks. |
| Role registry | [Skills](../../../services/ai_agent/agents/skills.py) combines planner, research, api, tool, reviewer and response with [eight specialists](../../../services/ai_agent/agents/domains.py) — excel, git, cicd, dotnet, react_express, csharp, cpp and ui_ux. | 14 loaded roles. Add the module and primary review grant via SPECIALISTS. Update the exact-set assertion in [Routing.test_permissions](../../../tests/test_ai_domains.py) without broadening General. The [older roadmap](../AGENT_ROADMAP.md) still lists seven specialists. |
| Routing | [Planner](../../../services/ai_agent/agents/system/planner.py) considers team assignments before non-personal specialist selection. domains.select checks grants and orders matches by earliest position, longest match then role ID. domains.answer rechecks the grant. | Require explicit requirements intent. Test overlap with Git, UI and technical questions. Keep chat analysis tool-free. |
| State and replay | [Contracts](../../../services/ai_agent/agents/contracts.py) derive specialist steps from the registry and reject unassigned execution. [Graph](../../../services/ai_agent/workflows/graph.py) builds specialist nodes, uses PostgresSaver on a separate connection and keys synchronous checkpoints by workflow UUID. | Reuse the single-role path. The team task types are research, api and lookup. Phase 19 needs explicit handoff contracts and fresh permission checks. |
| Retrieval | [Decision](../../../services/ai_agent/rag/decision.py) collects evidence. [Search and grounding](../../../services/ai_agent/rag/retrieve.py) filter active revisions, query scoped Chroma keys, recheck SQL rows and validate numbered references. | Reuse scope filters and citation validation. A valid reference number does not prove semantic support. Add clause provenance and reviewer decisions. |
| Usage | [Core invocation](../../../services/ai_agent/core/agent.py) uses [meter.invoke and collect](../../../services/ai_agent/storage/meter.py). The graph attributes calls to workflow, step, role and attempt. [Embeddings](../../../services/ai_agent/rag/embeddings.py) measure local MiniLM separately. | Keep ai_agent_token_usage authoritative. Replay must preserve original usage. Missing counts remain unknown. |
| Approval | Graph approval interrupts on action_id. The workflow approve/reject routes check approver permission, locked ownership, session and tool/rename_session before resuming a decision. | Reuse locking, idempotency and audit patterns only. Rename permission cannot approve requirements. Phase 11 needs independent reviewers and frozen revision digests. |
| Schema | [Database setup](../../../services/ai_agent/storage/database.py) serializes migrations by advisory lock, tracks sorted filenames in ai_migrations and initializes the checkpoint saver separately. 41 SQL files through [041](../../../services/ai_agent/storage/migrations/041_ui_correlation.sql). | Recheck numbering when adding schema. No migration reserved. Reuse identity, workflow, document and token tables before introducing [planned entities](DATA_MODEL.md). |

## Project chat walkthrough

Follow [test_project_sources](../../../tests/test_ai_rag.py) with the synthetic CFW profile and the prompt “Git CFW release status”.

1. Alice uploads two documents. The fixture assigns only the approved document UUID and grants git_review. The catalog lists knowledge for Alice and no available source for Bob under the same profile.
2. Each caller creates a CFW session. The chat route resolves the pinned profile. effective_payload requires document grounding because this profile has sources and lacks tool/chat.
3. The planner selects Git. The specialist combines the project instructions with its role instructions. The route lookup restricts ordinary project search to assigned IDs and permitted source types. SQL ownership checks still apply to each caller.
4. The provider fixture returns a numbered citation. ground rejects absent or out-of-range labels. Alice receives only the assigned source. Bob receives no citation. The test observes two model calls across the four ordinary and Git chat requests, both for Alice. The unassigned private text stays out of the prompt.
5. The graph reviews and composes the reply. Separate [domain integration tests](../../../tests/test_ai_domains.py) check planner → specialist → reviewer → response, idempotent replay and one ten-token provider fixture row per tested General specialist. These counts describe the metering fixture, not a measured CFW deployment.

## Profile comparison

A read-only in-memory probe used registry defaults and a validated copy of CFW with only git_review added. No saved grants changed.

| Profile | Source grants | Git CFW release status | Review my UI |
|---|---|---|---|
| General Assistant | knowledge, repository, chat_memory, lessons_learned | git | No specialist |
| CFW and FLeaT defaults | knowledge, repository, no assigned document IDs | No specialist | No specialist |
| CFW copy with git_review | Same project sources | git | No specialist |

Reproduce with `domains.select(prompt, profile)` for registry.GENERAL, registry.CFW, registry.FLEAT and a copy created by `registry.Assistant.model_validate({**registry.CFW.model_dump(), "skills": {**registry.CFW.skills, "git": ["git_review"]}})`. Selection alone does not authorize an evidence-free answer. Integration.test_project_evidence_required denies an excluded subject and avoids client creation when evidence is absent. The RAG test_git_inventory also checks FLeaT users with different accessible revisions and excludes the other account's text.

## Document boundaries

[Ingestion](../../../services/ai_agent/rag/ingest.py) accepts TXT, Markdown and PDF, with limits of 20 MiB, 500 PDF pages and 2,000 chunks. Text locations use line_start and line_end. PDFs use page. [Document storage](../../../services/ai_agent/storage/documents.py) and retrieval use document_id, revision, scope, chunk/vector identity and ordinal. The route records evidence by document_id, revision and chunk_id. Project assignment stores document UUIDs, so durable requirement evidence must separately pin revision and locator.

Reuse existing upload controls. Phase 05 needs bounded DOCX, XLSX and JSON adapters and explicit partial-read coverage. Phase 06 needs precise spans, draft identities and version provenance. Keep project guidance distinct from personal memory. No live vision service is required for this baseline.

## Reproduction

Run from the working tree above with the project virtual environment (Python 3.12.3 here), Docker Compose, [PostgreSQL 16 and Chroma 1.5.9](../../../compose.yaml), cached all-MiniLM-L6-v2 and the .NET SDK (10.0.116 here) for the local CatalogApi fixture. Leave RUN_AI_WEB unset. The [chat](../../../scripts/check-ai-chat.sh) and [retrieval](../../../scripts/check-ai-rag.sh) scripts generate separate Compose project names, credentials and dynamic local ports. They migrate their own databases and remove their volumes on exit. Retrieval stages originals in a temporary directory and exercises restart and local README indexing. Use only disposable fixtures and mocked BMF calls.

```bash
.venv/bin/python -m unittest tests.test_ai_domains
.venv/bin/python -m unittest tests.test_ai_rag.OfflineTests
RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh
bash scripts/check-ai-rag.sh
```

The standalone domain command intentionally omits PostgreSQL integration unless RUN_CHAT_POSTGRES is set. The chat wrapper supplies it against its own disposable database. Do not enable that flag against an existing shared database. See the [phase evidence](IMPLEMENTATION_STATUS.md#phase-01) for actual outcomes.
