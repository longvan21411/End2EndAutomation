# AI acceptance test report

See the [Git Agent release checks](git-agent/RELEASE.md) for the separate managed provider verification.

**2026-12-25 · Phase 11 · Local verification**

**Production release blocked.** The functional acceptance checks passed. Three runtime images exceed the G2 vulnerability threshold. No shared deployment, development credentials or persistent development volumes were changed.

## Notebook traceability

Paths in the implementation column are relative to [services/ai_agent](../../services/ai_agent/). API paths use /api/ai-agent. The tests exercise the application equivalents of the lessons. Counts below overlap between suites.

| Notebook | Implementation | API | Evidence and result | Remaining gap |
| --- | --- | --- | --- | --- |
| [01 · Hello LLM](../notebooks/01_hello_llm.ipynb) | config.py, core/llm.py | GET /status, POST /infer | [Provider tests](../../tests/test_ai_agent.py) passed with intercepted SDK traffic, timeout and error redaction checks | Live BMF access and deployment compatibility |
| [02 · LangChain](../notebooks/02_langchain.ipynb) | core/prompts.py, schemas.py, storage/chat.py | POST /chat, GET and POST /sessions, GET and DELETE /sessions/{id} | [Chat tests](../../tests/test_ai_chat.py) passed for restart, owner isolation, context limits, usage and replay | Long-running conversation load |
| [03 · Tool agent](../notebooks/03_tool_agent.ipynb) | tools/registry.py, tools/local.py, core/agent.py | POST /chat | [Tool tests](../../tests/test_ai_tools.py) passed for typed calls, tool budgets, permissions, timeouts and sanitized failures | Production grant review and live model tool selection |
| [04 · RAG](../notebooks/04_rag.ipynb) | rag/ingest.py, embeddings.py, retrieve.py, storage/documents.py | POST /documents, POST /search, POST /documents/{id}/reindex, DELETE /documents/{id} | [Document tests](../../tests/test_ai_rag.py) and [restore drill](../../scripts/check-ai-release.sh) passed with actual MiniLM, Chroma and PostgreSQL | Large-file isolation and representative corpus quality |
| [05 · Agentic RAG](../notebooks/05_agentic_rag.ipynb) | rag/decision.py, storage/memory.py | POST /chat, GET and PUT /memory, POST /memory/entries | [Decision tests](../../tests/test_ai_decision.py) passed for source selection, bounded searches, bad references and personal memory access | English routing and evidence quality beyond fixtures |
| [06 · LangGraph](../notebooks/06_langgraph.ipynb) | workflows/graph.py, store.py, review.py | GET /workflows/{id}, POST /workflows/{id}/approve, /reject and /retry | [Workflow tests](../../tests/test_ai_workflows.py) passed for restart, conflict, rejection and crash recovery. Restored approval replay produced one committed decision | Only session rename is approval-enabled |
| [07 · MCP](../notebooks/07_mcp.ipynb) | mcp/client.py, tools/registry.py and [catalog](../mcp_demo/) | GET /mcp/servers, GET /mcp/tools, POST /chat | [MCP tests](../../tests/test_ai_mcp.py) passed with real stdio, .NET 10 and 1299 × 3 = 3897 cents. Container health and product lookup passed | Live BMF and remote MCP are outside this run |
| [08 · Multi-agent](../notebooks/08_multi_agent.ipynb) | agents/team.py, workflows/graph.py | POST /chat, GET /workflows/{id}/history | [Team tests](../../tests/test_ai_team.py) passed for concurrent specialists, exact citations, HTTP and body validation and partial failure | Probes measure the Flask worker, external ingress remains untested |

## Passed

| Check | Result |
| --- | --- |
| `.venv/bin/python -m unittest discover -s tests -p 'test_*.py'` | 87 collected, 71 passed and 16 skipped. Includes existing platform routes, smoke tests, [operational limits and telemetry](../../tests/test_ai_operations.py), filesystem Trivy and root OSV checks |
| `scripts/check-ai-storage.sh` | PostgreSQL row and Chroma vector search survived recreation |
| `RUN_MCP_CATALOG=1 scripts/check-ai-chat.sh` | 16 passed, including repeated migrations and a fresh process resuming approval |
| `scripts/check-ai-rag.sh` | 18 checks across four runs, including repository indexing, storage restart, memory, parallel research and probe failures |
| `RUN_AI_WEB=1 scripts/check-ai-rag.sh` | Two [Chromium scenarios](../../web/tests/workspace.spec.ts) passed with a cached runtime. Covered desktop and mobile, keyboard access, document lifecycle, cited Markdown, decisions, denied access and service recovery |
| `scripts/check-ai-release.sh bmf-phase11-test` | Built API ran as UID 10001. Existing Newt AI, FinQ, items and health checks passed. Verified UI, anonymous session denial and metrics. Restored SQL, vectors and originals to a second project, then verified search, reindex, preserved workflow state, approval replay and aggregate measurements |
| Optional catalog | Built .NET 10 image, verified non-root execution with dropped capabilities, Docker health and GET /products/1. Trivy found zero high or critical issues in the scanned image |
| Static and build checks | Ruff lint and formatting, Git whitespace, shell syntax, YAML parsing, Compose configuration, web Prettier, TypeScript and Vite build, npm audit and both Docker builds passed |

The Docker daemon proxy refused the initial Microsoft registry pull. The official .NET runtime and SDK images were downloaded through the shell proxy, checked against their registry digests, and loaded locally. The API build also used cached base images and the shell package proxy. Temporary storage stacks were removed.

## Failed

Trivy 0.76.2 scanned local images using `trivy image --image-src docker --scanners vuln --severity HIGH,CRITICAL --exit-code 1 IMAGE`. Counts are package findings. They can include the same advisory in several packages. Image IDs below identify the tested local builds. Tags can change.

| Image | Image ID prefix | High | Critical | Findings with listed fixes | Gate |
| --- | --- | ---: | ---: | ---: | --- |
| bmf-phase11-test | f4a52b8efd32 | 53 | 0 | 0 | Failed |
| chromadb/chroma:1.5.9 | a221f3391b5e | 119 | 3 | 70 | Failed |
| postgres:16-alpine | f67ed0fd7192 | 32 | 1 | 33 | Failed |
| bmf-phase11-catalog | 6b067d31f5d7 | 0 | 0 | 0 | Passed |

The API findings were Debian packages. Removing notebook and lint tooling reduced runtime dependencies but left the OS findings unchanged. Chroma critical findings affected perl-base (CVE-2026-13221, CVE-2026-42496 and CVE-2026-8376). The PostgreSQL image critical finding was in the Go standard library (CVE-2025-68121). No exclusions or severity overrides were added.

## Skipped

- Fifteen integration tests skipped in default discovery ran separately with disposable services. The remaining opt-in BMF test was skipped. No upstream model credentials were used.
- No hosted GitHub Actions execution, shared rollout, external ingress checks, load tests, non-Chromium browser checks or live notebook execution. Workflow YAML and local equivalents were checked.

## Blocked and next action

G2 release is blocked by the three failing runtime scans. Select patched, compatible image builds and record their digests. Validate database and vector format compatibility in an isolated restore before changing a persistent deployment. Repeat all image scans, migration, browser, recovery and smoke checks. Keep the block in place until the release threshold passes. Before rollout, confirm production identity, least-privilege roles, entry-point throttling, retention and backup ownership using the [operations guide](OPERATIONS.md).
