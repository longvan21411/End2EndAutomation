# Research Agent Phase 01 — Existing implementation audit

2027-01-01 UTC · [Implementation register](IMPLEMENTATION_STATUS.md) · [Verification](#verification)

## Decision

Proceed with Phase 02 collection management on isolated infrastructure. The application already stores documents, indexes them for retrieval and assigns document IDs to User Agents. The missing feature is a reusable, managed collection of those documents. Adding a collection must preserve each caller's access and the current project boundary.

The running development installation needs a separate upgrade assessment. No deployment, shared migration, new permissions, external imports or application changes were part of this audit.

## Baseline and scope

- Checkout at `33c51fd783d204e76151eb0ad95eb8e9e474ecdc` with pre-existing local CFW changes through migration 055. Source fingerprint below includes untracked application files.
- Local readiness returned HTTP 200. A read-only PostgreSQL transaction found 17 migrations through `017_agent_revisions.sql`, one managed profile, enabled, zero document IDs in stored current profiles, zero documents and no `ai_project_sources` table. These counts exclude deployment overrides. Readiness alone does not establish compatibility.
- No authenticated account inventory was taken from the running service. Effective production grants, permitted URL roots, connector credentials, retention and owner approvals remain unknown. All behavioral checks used synthetic identities and disposable infrastructure.

## What happens today

1. **Select the User Agent.** [System detail](../../../web/src/system-detail.tsx) offers a single User Agent selector and links to editable profiles. Research has Overview, Skills, Permissions and History. Knowledge and Indexing tabs in that generic view are Git-specific. [Profile editing](../../../web/src/agents.tsx) already uploads, selects and previews project documents. Canceling profile edits leaves a successful personal upload in Documents.
2. **Resolve access.** [Registry](../../../services/ai_agent/agents/registry.py) and [management](../../../services/ai_agent/storage/management.py) build the directory. General is built in. Without explicit deployment profiles, managed versions can replace CFW and FLeaT defaults. Explicit deployment entries win over same-ID database entries. Other stored entries can still appear. Enabled state and subject restrictions filter availability. Effective Research skills drop repository access for non-readers. An assignment by itself gives another account no access to the owner's personal file.
3. **Ingest and persist.** [Routes](../../../services/ai_agent/routes.py) expose `POST /documents`, document list/detail, reindex, delete and `POST /search` under `/api/ai-agent`. [Parsing](../../../services/ai_agent/rag/ingest.py) accepts TXT, Markdown and PDF, up to 20 MiB, 500 PDF pages and 2,000 chunks. [Storage](../../../services/ai_agent/storage/documents.py) writes original files to configured storage, vectors to Chroma and metadata, current chunks, locators and cleanup work to PostgreSQL. Duplicate detection is scoped. Replacement changes the revision and queues cleanup. A revision number alone does not guarantee archival access to old text.
4. **Retrieve.** [Planner](../../../services/ai_agent/agents/system/planner.py) routes by request and grants. [Research](../../../services/ai_agent/agents/system/research.py) uses [source selection](../../../services/ai_agent/rag/decision.py) to split questions, refine missing terms and deduplicate evidence within three searches. The team path offers up to three candidates, bounded by top_k. [Retrieval](../../../services/ai_agent/rag/retrieve.py) filters accessible revisions and assigned IDs. Personal memory and lessons follow separate local paths. Reviewed project excerpts can stay local. Ordinary grounded generation uses evidence with tools disabled.
5. **Verify and deliver.** [Workflow](../../../services/ai_agent/workflows/graph.py) passes results to [Reviewer](../../../services/ai_agent/agents/system/reviewer.py). Team candidates are checked against source identity, revision, locator, access and excerpt digest. Ordinary retrieval checks citation visibility. [Response](../../../services/ai_agent/agents/system/response.py) rechecks evidence before delivery. These checks cannot prove the accuracy of every generated claim.

## Existing boundaries to preserve

| Area | Finding | Consequence |
|---|---|---|
| Research grants | General has knowledge, repository, chat_memory and lessons_learned. Default CFW and FLeaT have knowledge and repository, with empty document sets. | Never inherit personal memory or lessons through collection membership. An empty project assignment must stay empty. |
| Project governance | [Project sources](../../../services/ai_agent/rag/project_knowledge.py) already support category, authority, audience, revision and expiry. [Migration 050](../../../services/ai_agent/storage/migrations/050_project_sources.sql) records project decisions and corpus state. | Keep reviewed project publication separate from organizing personal files. Do not bypass withdrawal, expiry or source review. |
| Remote sources | [Official imports](../../../services/ai_agent/rag/official.py) use approved publisher paths, pinned commits and file hashes. Local repository ingestion uses a short approved path list. | Neither mechanism accepts a general website root. No generic Research crawler, Confluence or SharePoint sync was found. |
| User Agent assignment | Profile editor saves individual document IDs with a compatible Research skill. Chat discovery intersects assigned IDs with readable indexed scopes. | Multi-agent collection assignment needs explicit modeling. Saving a collection must never expand document access. |

## Verification

2027-01-01 02:19–02:22 UTC · Python 3.12.3 · Node 24.22.2 · Chromium 148 · isolated PostgreSQL and Chroma. **30 Python tests and 5 browser journeys passed, no skips in the final selections.** This is a focused development baseline. No live provider, connector or production data was tested.

| Check | Observed result |
|---|---|
| Registry inspection | `configured("")` produced General, CFW and FLeaT with the grants above. `configured("[]")` produced only General before the database overlay. |
| First fixture batch | 25 passed. Upload validation, PDF page citations, duplicate detection, project assignment, account filtering, grounded retrieval, memory, official publisher controls, planning and ranking. |
| Restart | 1 passed. The indexed fixture survived container recreation. A second account could neither read, reindex nor delete it. Reindex, replay and cleanup checks passed. |
| Repository and team | 4 passed after README indexing. Verified restricted repository access, parallel research, lookup timeout and partial results. The initial focused run omitted repository seeding and all three team integration cases lacked citations. Repeating with the repository fixture restored them without implementation changes. |
| Built UI | 5 passed in [workspace.spec.ts](../../../web/tests/workspace.spec.ts). Cited answer and session lifecycle, agent switching, authorized edits, reader denial, assignment and preview after reopening. |
| Cleanup | Disposable projects and volumes removed. The application source fingerprint was unchanged before and after verification. |

### Reproduction

Use [check-ai-rag.sh](../../../scripts/check-ai-rag.sh) from the repository root. The standard full runner includes the restart and repository seed sequence. To reproduce the focused selection, run the following **inside the runner's disposable environment after its initial migration**, with its temporary originals directory and cleanup trap active. The shell functions below belong to that runner.

```bash
export RUN_AI_RAG=1
"$python_bin" -m unittest tests.test_cfw_knowledge.Ranking tests.test_ai_rag.OfflineTests \
  tests.test_ai_rag.Integration.test_upload tests.test_ai_rag.Integration.test_project_sources \
  tests.test_ai_team.TeamTests tests.test_ai_decision tests.test_ai_official
compose down
start
"$python_bin" -m unittest tests.test_ai_rag.Integration.test_restart
"$python_bin" -m services.ai_agent.index_repository README.md
"$python_bin" -m unittest tests.test_ai_rag.Integration.test_repository tests.test_ai_team.Integration
```

For the browser selection, use a compatible `CHROMIUM_PATH` and runtime libraries. The following commands run from the repository root.

```bash
RUN_AI_WEB=1 AI_WEB_GREP='document, cited answer|agent selection isolates|authorized agent editing|reader cannot edit|assign, preview and reopen' bash scripts/check-ai-rag.sh
git ls-files --cached --others --exclude-standard -z -- services web tests scripts app.py | sort -z | xargs -0 sha256sum | sha256sum
```

Application fingerprint for this checkout was `55ddebb2432ac57c5c1c0ac29f0ffb4ac8eb48bac9e9e91a8588eed9dcd358d8`. The existing local changes were preserved. No application rollback is needed.
