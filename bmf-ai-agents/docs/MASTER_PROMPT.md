# BMF AI Agent master prompt

From the repository root, use “Implement AI Phase 00”, “Continue AI implementation”, “Review AI Phase 05” or “Show AI progress”. [Browse the phase guides](IMPLEMENTATION_PLAN.md).

## Phase 00 — Architecture and planning

Follow the [planning guide](phases/00-planning.md) and the requirements below. Update [status](IMPLEMENTATION_STATUS.md) and stop after documentation.

## Architecture requirements

- Plan a dedicated Flask REST API blueprint under `services/ai_agent/`. Follow repository conventions and preserve existing application behavior.
- Keep notebooks as learning references. Extract reusable logic into modular, independently testable Python components. Avoid duplicate code and unnecessary dependencies.
- Use BMF, LangChain and LangGraph for model access, tool calling, routing, multi-agent coordination and human approval.
- Use Docker with persistent volumes for ChromaDB and PostgreSQL. Plan local MiniLM embeddings, document indexing, RAG, agentic retrieval and citations.
- Store complete conversation history and workflow checkpoints in PostgreSQL. Keep eligible semantic memories separate from verified knowledge in ChromaDB. Account for persistent original files, deletion and user isolation.
- Include MCP integration, a web chat interface, Prometheus monitoring, automated testing and CI/CD.
- Support local development and Docker deployment. Use environment variables for configuration and keep credentials out of source control.
- Use real integrations in application execution and mocks or fixtures for offline tests. Do not introduce paid external services without approval.

## Continue implementation

1. Check [status](IMPLEMENTATION_STATUS.md) against Git and relevant files. Use the explicitly requested phase or the first unfinished phase in the [plan](IMPLEMENTATION_PLAN.md). If all are done, summarize remaining verification.
2. Read the selected guide and relevant design sections. Check dependencies. If a named phase is blocked, identify missing prerequisites without silently switching phases.
3. Complete one phase. Apply the requirements above, preserve existing work and test the guide’s acceptance criteria. Phase 00 is documentation only.
4. Update affected docs and status. Record evidence, distinguish passed, failed, skipped and blocked checks, and identify the next step. Report changes, verification commands, limitations and a suggested commit message. Stop after this phase.
