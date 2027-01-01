# AI implementation status

**Next action** — Resolve the runtime image scan failures in the [acceptance report](ACCEPTANCE_TEST_REPORT.md) and repeat G2 verification before release. All planned implementation phases have been addressed.

| Phase | State | Evidence or outstanding work |
| --- | --- | --- |
| 00 | Complete | [Architecture and notebook mapping](ARCHITECTURE.md), [API](API_DESIGN.md), [data model](DATA_MODEL.md) and [plan](IMPLEMENTATION_PLAN.md) reviewed against the checkout |
| 01 | Complete | [Storage guide](STORAGE.md) and [isolated test](../../scripts/check-ai-storage.sh) verified persistence |
| 02 | Complete | [BMF setup](BMF.md), [Flask routes](../../services/ai_agent/routes.py) and [tests](../../tests/test_ai_agent.py) |
| 03 | Complete | [Persistent chat](CHAT.md), [migration](../../services/ai_agent/storage/migrations/001_chat.sql) and [tests](../../tests/test_ai_chat.py) |
| 04 | Complete | [Tool catalog](TOOLS.md), [registry](../../services/ai_agent/tools/registry.py), [agent loop](../../services/ai_agent/core/agent.py) and [tests](../../tests/test_ai_tools.py) |
| 05 | Complete | [RAG setup](RAG.md), [migration](../../services/ai_agent/storage/migrations/002_documents.sql), [retrieval](../../services/ai_agent/rag/retrieve.py) and [verification](../../scripts/check-ai-rag.sh) |
| 06 | Complete | [Routing and memory](AGENTIC_RAG.md), [migration](../../services/ai_agent/storage/migrations/003_memory.sql), [search policy](../../services/ai_agent/rag/decision.py) and [replays](../../tests/test_ai_decision.py) |
| 07 | Complete | [Workflow setup](WORKFLOWS.md), [migration](../../services/ai_agent/storage/migrations/004_workflows.sql), [graph](../../services/ai_agent/workflows/graph.py) and [tests](../../tests/test_ai_workflows.py) |
| 08 | Complete | [MCP setup](MCP.md), [managed client](../../services/ai_agent/mcp/client.py) and [catalog tests](../../tests/test_ai_mcp.py) |
| 09 | Complete | [Multi-agent guide](MULTI_AGENT.md), [roles](../../services/ai_agent/agents/team.py), [graph](../../services/ai_agent/workflows/graph.py), [migration](../../services/ai_agent/storage/migrations/005_agent_usage.sql) and [tests](../../tests/test_ai_team.py) |
| 10 | Complete | [Web setup](WEB.md), [React workspace](../../web/src/main.tsx), [browser tests](../../web/tests/workspace.spec.ts) and [Docker build](../../Dockerfile) |
| 11 | Implemented, release blocked | [Operations](OPERATIONS.md), [acceptance report](ACCEPTANCE_TEST_REPORT.md), [metrics](../../observability/ai.py) and [restore drill](../../scripts/check-ai-release.sh) |

## Phase 11 checks

- Passed 71 of 87 default tests with 16 skipped. Reran storage-backed and catalog coverage separately. Passed 16 chat and MCP tests, 18 RAG checks, both Chromium scenarios and standalone storage recreation. Live BMF was skipped.
- Passed local API and catalog Docker builds, non-root checks, existing service smoke checks and a full backup and restore rehearsal. Verified the restored index, original file reindexing, a pending decision and its idempotent replay. Checked the updated G1 and G2 definitions locally. Hosted jobs and shared deployment were not run.
- Failed the high and critical severity gates for the API, PostgreSQL and Chroma runtime images. Catalog image, source compliance checks and npm audit passed. See [scan details and release criteria](ACCEPTANCE_TEST_REPORT.md#failed).

## Phase 10 checks

### Workspace extensions

- The [updated requirements](phases/10-frontend.md) cover connection recovery, indexing results, agent diagnostics, log exports, health checks and [Data Explorer](WEB.md#data-explorer). Apply migrations through 009 for these features. [Agent tokens](WEB.md#agent-tokens) requires migration 010.
- Agent tokens passed 23 storage and RAG checks, 20 chat, workflow and MCP checks and 24 Chromium tests. These suites overlap. Tests used isolated databases and simulated BMF replies. Live local checks verified the built dashboard, historical workflow details and separate BMF and MiniLM totals against metadata exports without requesting inference.
- The latest explorer verification passed 21 storage and RAG checks and 22 Chromium tests. Default Python discovery ran 95 tests with 76 passed and 19 skipped. These results are separate from the Phase 11 release gates.
- Local inspection found 17 PostgreSQL tables and one ChromaDB collection. Two indexed documents matched their original checksums and all 27 and 60 expected vectors respectively. Catalog contents vary by installation.

### Initial workspace verification

- Passed both Chromium scenarios with `RUN_AI_WEB=1 scripts/check-ai-rag.sh` against disposable PostgreSQL, Chroma, MiniLM and Flask. Exercised chat creation, reopening, deletion, cited Markdown, document upload, search, reindex and deletion, workflow history, approval, rejection, keyboard input, theme switching, denial and resume after model failure. Used cached Chromium and its runtime libraries after the initial launch lacked system libraries. Inspected 1200 × 790 and 375 × 740 previews.
- Passed `.venv/bin/python -m unittest discover -s tests -p 'test_*.py'` with 68 passed and 16 skipped. Passed TypeScript and Vite build, Prettier, Ruff, Compose configuration, Git whitespace and local documentation checks.
- Built the root Dockerfile and ran the image with Gunicorn on an ephemeral loopback port. Verified /ai/, JS and CSS, content security policy, JSON home and anonymous session denial. The Docker daemon proxy refused the Node base image pull. Fetched the official node:24-slim image through the shell proxy, verified digests and loaded the local image. Test services and disposable volumes were removed.
- Initial verification covered in-memory authentication and rename approval. The current [browser connection](API_DESIGN.md#browser-connection) uses a tab-bound signed cookie. No live BMF calls, external deployment, other browser engines or production identity checks were performed. Credentials and development data were unchanged.

## Phase 09 checks

- Passed three focused tests with `.venv/bin/python -m unittest tests.test_ai_team.TeamTests` for routing, false citations, bad HTTP codes, unexpected statuses, timeouts and permissions.
- Passed 18 checks across four runs of `scripts/check-ai-rag.sh`. Verified three concurrent specialists using a barrier, one reviewer, indexed README deployment quotes, all three in-process Flask probes, replay and retained evidence during partial failures.
- Passed 16 checks with `RUN_MCP_CATALOG=1 scripts/check-ai-chat.sh` including repeated migrations, model usage by role, workflow recovery and the real MCP catalog. Disposable projects were removed.
- Passed `.venv/bin/python -m unittest discover -s tests -p 'test_*.py'` with 68 passed and 16 skipped. Storage and catalog checks ran separately. Ruff lint and formatting, Git whitespace, documentation links and JSON examples passed.
- Apply migration 005 before starting workers. The planner uses English rules and returns verified excerpts. Live BMF, external ingress and image rebuilds were outside these checks. Existing development data and credentials were unchanged.

## Phase 08 checks

- Passed 16 tests with `RUN_MCP_CATALOG=1 scripts/check-ai-chat.sh`. A disposable .NET 10 catalog and PostgreSQL exercised real MCP discovery, product lookup, 1299 × 3 = 3897 cents through the LangGraph tools node, saved history, missing products, division by zero and recovery. Tested permissions, deadline cancellation and unrelated chat during server failure with fixtures. The sandbox blocked the asyncio wakeup socket, so runtime checks ran outside it.
- The first full suite flagged OSV resolution of python-multipart 0.0.9. Pinned the installed 0.0.37 in root requirements. Reran `.venv/bin/python -m unittest discover -s tests -p "test_*.py"` with 65 passed and 14 skipped, including opt-in storage, catalog and live BMF tests. Compliance passed.
- Passed Ruff lint and formatting, pip check, Compose configuration for ai and mcp, documentation links, JSON examples and Git whitespace checks. Live BMF and container builds remain unverified. Existing credentials were unchanged. Grant MCP tools explicitly and start the catalog before using product lookup.

## Phase 07 checks

- Passed `scripts/check-ai-chat.sh` with 11 tests on disposable PostgreSQL. Applied migrations twice, resumed approval from a fresh process, rejected unauthorized and conflicting decisions, checked refusal and bounded retries, and deleted pending and completed workflows. Simulated a crash after the rename commit and verified the original execution marker on recovery.
- Passed `scripts/check-ai-rag.sh` with 16 checks across four processes using PostgreSQL, Chroma, MiniLM and simulated BMF responses through the graph. Both disposable stacks were removed.
- Passed `.venv/bin/python -m unittest discover -s tests -p 'test_*.py'` with 61 passed and 13 skipped. Twelve storage tests ran separately above. Live BMF was skipped. Ruff lint and formatting, pip check, Compose configuration, local links and Git whitespace passed.
- Only explicit session renaming requires approval in this phase. Configure AI_AGENT_APPROVERS and apply migrations before use. Existing development data and credentials were unchanged. The optional API image was not rebuilt.

## Phase 06 checks

- Passed `scripts/check-ai-rag.sh` with 16 checks across four processes. Six offline replays cover routing, follow-ups, refinement, deduplication, invalid references and missing evidence within three attempts. PostgreSQL, Chroma HTTP and MiniLM verified cross-session recall, isolation, opt-in, lesson approval, opt-out, session deletion, hidden references and recovery from failed writes and deletes. The disposable stack was removed.
- Passed `.venv/bin/python -m unittest discover -s tests -p 'test_*.py'` with 61 passed and eight skipped. Seven storage tests ran separately above. Live BMF remains opt-in and unverified. Ruff lint, formatting, Git whitespace, shell syntax and local documentation link checks passed.
- Routing uses English heuristics. Memory is off by default and requires per-message approval. Only completed user text up to 500 characters qualifies. Cleanup retries require the [operator command](AGENTIC_RAG.md#deletion-and-recovery). Existing development databases were left unchanged. Apply migrations before restarting the host API.

## Phase 05 checks

- Passed `scripts/check-ai-rag.sh` with nine checks across three processes using PostgreSQL 16, Chroma HTTP and real local MiniLM. Retrieved GET /metrics on page 1 after application and storage recreation without rebuilding the index. Verified duplicates, replacements, deletion, failed builds, cleanup recovery, missing evidence, repository access and user isolation. BMF responses were simulated.
- Passed `.venv/bin/python -m unittest discover -s tests -p 'test_*.py'` with 55 passed and seven skipped. Six storage tests ran separately above. Live BMF calls remain opt-in and skipped. Ruff lint and formatting, whitespace, documentation links and Compose validation passed.
- The first dependency scan flagged the Chroma Python package. The app now uses ONNX Runtime directly and Chroma v2 HTTP. Trivy and OSV passed for the revised application requirements. Notebook extras still pin the flagged Python package. Keep Chroma private and review the separate server image before shared deployment.
- Docker's daemon proxy refused the base pull. Loaded the official Python image after verifying registry digests and built with the shell proxy. The optional Compose API passed an isolated smoke test with the verified model cache. After recreating the API, search retrieved page 1 and reindex rebuilt revision 2 from the named originals volume. Development volumes and credentials were left unchanged.

## Phase 04 checks

- Passed six tests with `.venv/bin/python -m unittest tests.test_ai_tools`. Covered 17 × 23, Bangkok time, item 2, missing items, listing, all three probes together, selected metrics, permissions, timeout, limits and a tool-free response. Verified a LangChain calculator exchange with intercepted HTTP.
- Passed all six checks in `scripts/check-ai-chat.sh` including PostgreSQL summary storage, sanitized failures and idempotent replay. The temporary project was removed.
- Passed `.venv/bin/python -m unittest discover -s tests -p 'test_*.py'` with 51 passed and four skipped. Three PostgreSQL tests ran separately above. Ruff lint, formatting and Git whitespace checks passed.
- Skipped live BMF usage. Confirm deployment tool support and review per-user read permissions before rollout. Public items and metrics remain worker-local.

## Phase 03 checks

- Passed `scripts/check-ai-chat.sh` with five checks against isolated PostgreSQL 16 after correcting a composite foreign key in the first migration attempt. Verified repeat migration, saved project context across workers and process restart, owner isolation, cascade deletion, usage, pagination, bounded context, concurrent turn rejection and replay after timeout. Test resources removed.
- Passed `.venv/bin/python -m unittest discover -s tests -p 'test_*.py'` with 45 passed and three skipped. The two PostgreSQL tests ran separately above. Live BMF remains opt-in and unverified. Ruff lint, formatting and Git whitespace checks passed.
- Development credentials and databases unchanged. Configure individual tokens and run the [migration command](CHAT.md) before enabling chat. Production identity and retention decisions remain open.

## Phase 02 checks

- Passed `.venv/bin/python -m unittest tests.test_ai_agent` with eight offline tests. Both SDK paths were checked with intercepted HTTP. Also verified fresh startup and existing services with empty BMF credentials.
- Passed `.venv/bin/python -m unittest discover -s tests -p 'test_*.py'` with 42 passed and one skipped after allowing localhost and network access for smoke and compliance checks. Ruff lint, formatting and Git whitespace checks passed.
- Skipped opt-in live BMF invocation. Gateway connectivity remains unverified. Configure AI_AGENT_TOKEN separately from the upstream key. It grants one application identity only.

## Phase 01 checks

- Passed Compose configuration validation and `scripts/check-ai-storage.sh`. Both services became healthy after each startup. PostgreSQL returned the saved row and Chroma client 1.5.9 retrieved the saved document by vector after container recreation. Test resources were removed.
- Docker daemon proxy refused pulls. Loaded verified official Linux amd64 images via the shell proxy for this test. Other hosts need registry access or cached images.
- Backup and restore are documented, not exercised. Development credentials and existing volumes remain unchanged.

## Phase 00 checks

- Passed source review of eight notebooks, MCP demo, Flask services, observability, build and release paths. Reviewed chat ownership, citations, approval transitions and deletion across the proposed contracts.
- Passed static documentation checks for five deliverables, local links and headings, ordered dependencies, notebook coverage, Mermaid block structure and JSON examples. Recheck with Python pathlib, json and the phase index from the repository root.
- Skipped runtime tests, container startup and live BMF calls for documentation-only work. Mermaid rendering remains unverified. No Phase 00 blockers.

Before production, confirm identity and approval roles, retention and source-deletion policy, model access, image compatibility and multi-worker behavior. See [deployment risks](ARCHITECTURE.md#deployment-and-remaining-risks).

After each phase, split out its row, record checks and blockers, and update the next action.
