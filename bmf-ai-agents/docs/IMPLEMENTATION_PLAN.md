# AI implementation plan

For **UI/UX Agent Phase NN**, see the separate [plan](ui-ux-agent/IMPLEMENTATION_PLAN.md) and [register](ui-ux-agent/IMPLEMENTATION_STATUS.md).

For **React Node Agent Phase NN**, use the separate [React/Node.js Expert plan](react-node-agent/IMPLEMENTATION_PLAN.md) and [register](react-node-agent/IMPLEMENTATION_STATUS.md).

The separate [Git Agent Expert roadmap](git-agent/IMPLEMENTATION_PLAN.md) uses **Git Agent Phase NN** for its 17 phases.

The [13-phase agent architecture roadmap](AGENT_ROADMAP.md) tracks the agent extensions to this plan. Its phases are independent of the AI phase numbers below.

The proposed [Agent Knowledge roadmap](AGENT_KNOWLEDGE.md#knowledge-roadmap) covers project knowledge, approved learning and evaluation. Use **Agent Knowledge Phase NN** for that work.

Use **Implement AI Phase NN** for one phase. **Continue AI implementation** follows [current progress](IMPLEMENTATION_STATUS.md) in numeric order. Apply the [master requirements](MASTER_PROMPT.md#architecture-requirements). Dependencies are phase numbers. Each guide defines its own checks.

| Phase | Guide | Depends on | Acceptance summary |
| --- | --- | --- | --- |
| 00 | [Architecture and planning](phases/00-planning.md) | None | All five designs or tracking files agree, all eight notebooks mapped |
| 01 | [Persistent Docker infrastructure](phases/01-docker.md) | 00 | Both isolated databases retain sample records across container recreation |
| 02 | [Flask service and BMF integration](phases/02-bmf.md) | 00 | Mocked inference works and missing BMF settings leave existing routes usable |
| 03 | [Chat and persistent history](phases/03-chat.md) | 01, 02 | History survives restart and other users cannot access it |
| 04 | [Tool calling](phases/04-tools.md) | 03 | Typed tools enforce limits and handle errors |
| 05 | [Persistent RAG and document management](phases/05-rag.md) | 03 | Sample PDF cites page 1 after restart with no duplicate or deleted chunks |
| 06 | [Agentic RAG and semantic memory](phases/06-agentic-rag.md) | 05 | Replay verifies the three-search limit, memory isolation and deletion |
| 07 | [LangGraph workflows and approval](phases/07-langgraph.md) | 04, 06 | Approval resumes exactly one action after restart |
| 08 | [MCP integration](phases/08-mcp.md) | 04, 07 | Catalog lookup and arithmetic recover after tool failure |
| 09 | [Multi-agent orchestration](phases/09-multi-agent.md) | 07, 08 | Parallel probe and research results survive partial failure |
| 10 | [Web application](phases/10-frontend.md) | 09 | Accessible workspace covers chat, indexing, approvals, recovery, tracing, [token reports](WEB.md#agent-tokens), logs, health and [Data Explorer](phases/10-frontend.md#data-explorer-requirements) |
| 11 | [Production readiness and acceptance](phases/11-production.md) | 10 | G1 and G2 checks and notebook traceability report document release readiness |

## Verification strategy

Use the [notebook migration map](ARCHITECTURE.md#notebook-migration-map) to locate examples for phases 02–09. Phase 01 precedes the first durable feature. Phases 02 and 05 can proceed independently of 01 and 04 respectively once their listed prerequisites are met. Keep numeric order for continuation requests.

1. **Before a phase**, compare [status](IMPLEMENTATION_STATUS.md) with the checkout. Check the selected guide and relevant [API](API_DESIGN.md) and [data](DATA_MODEL.md) sections. Keep the Flask service usable when optional dependencies are unavailable.
2. **During development**, add deterministic unit tests under tests/ using injected clients, recorded decisions and isolated fixtures. Exercise input validation, permission failures, timeouts and replay. Preserve [application tests](../../tests/test_app.py) and [probe tests](../../tests/test_observability.py).
3. **For integrations**, use isolated Compose projects and test records. Exercise migrations, worker restarts, deletion and recovery. Separate live BMF tests from offline CI. Confirm endpoint format, tool support and evidence quality with an authorized deployment. Run catalog checks against a disposable ASP.NET service.
4. **Before merging code**, use the [checklist](../../CHECKLIST.md) and [developer guide](../../instruction.md). Mirror [G1](../../.github/workflows/ci-gate-g1.yml) with Python 3.12, `ruff check .`, `ruff format --check .` and `python -m unittest discover -s tests -p "test_*.py"`. Extend the root dependency scan to cover added runtime sets.
5. **For release**, preserve [G2](../../.github/workflows/cd-gate-g2.yml), the existing [Gunicorn deployment](../../scripts/deploy.sh) and [smoke checks](../../scripts/smoke-test.sh). Add isolated container, browser and restart checks before using the new stack in shared environments. Record live checks separately from mocked results.

Follow the phase guide for detailed acceptance checks. Record passed, failed, skipped and blocked checks with reproduction commands. Pause at the selected phase boundary.
