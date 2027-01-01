# AI Phase 00 — Architecture and planning

Act as a senior AI application architect and Python engineer. Plan how to turn the eight notebooks into an AI Agent application integrated with EndtoEndAutomation. Limit this phase to repository analysis and documentation. Stop before changing application code.

Inspect the current checkout, including these examples in `bmf-ai-agents/notebooks/`.

| Notebook | Capability to carry forward |
| --- | --- |
| 01_hello_llm.ipynb | BMF configuration and model invocation |
| 02_langchain.ipynb | Templates, structured output and conversation history |
| 03_tool_agent.ipynb | Tool selection, execution and tracing |
| 04_rag.ipynb | PDF indexing, local embeddings, retrieval and citations |
| 05_agentic_rag.ipynb | Evidence review and bounded search |
| 06_langgraph.ipynb | Routing, checkpoints, human approval and resumption |
| 07_mcp.ipynb | MCP discovery and catalog integration |
| 08_multi_agent.ipynb | Specialist routing, parallel execution and review |

Inspect `bmf-ai-agents/mcp_demo/`, `app.py`, `services/`, `observability/`, `tests/`, `Dockerfile`, dependency files, `.github/workflows/`, project documentation and development scripts. Distinguish existing behavior from proposed functionality and identify anything that needs live verification.

Apply the [architecture requirements](../MASTER_PROMPT.md#architecture-requirements).

## Deliverables

Create or update these files under `bmf-ai-agents/docs/`. Preserve verified progress and existing decisions unless evidence warrants a change.

| File | Contents |
| --- | --- |
| ARCHITECTURE.md | Mermaid diagrams, component boundaries, module structure and notebook-to-module mapping |
| IMPLEMENTATION_PLAN.md | Phases, dependencies, acceptance criteria, test strategy and verification steps |
| IMPLEMENTATION_STATUS.md | Current progress, supporting evidence, blockers and next phase |
| API_DESIGN.md | Endpoint contracts, validation, access controls and error handling |
| DATA_MODEL.md | Schemas, collection ownership, persistence, retention and deletion |

## Verification

Check the [phase index](../IMPLEMENTATION_PLAN.md) against all eight notebooks. Verify that API contracts, data ownership and workflow diagrams agree. Confirm all five deliverables exist and record remaining risks. Summarize recommended decisions and stop before changing application code.
