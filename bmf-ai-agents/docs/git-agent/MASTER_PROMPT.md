# Git Agent Expert short prompts

Use these requests from the repository root. The [phase register](IMPLEMENTATION_STATUS.md) and linked guides supply context so prompts can stay short.

| Request | Action |
|---|---|
| `Implement Git Agent Phase 01` | Implement and verify the named phase only. Substitute any number from 01 to 17. |
| `Implement Git Agent Phases 01–03` | Process the inclusive range in order. Verify and record each phase before starting the next. Stop at the first unresolved gate. |
| `Continue Git Agent implementation` or `Resume Git Agent implementation` | Resume the first incomplete phase, checking existing work and recorded blockers first. Complete one phase. If all are verified, report completion. |
| `Show Git Agent progress` or `Show Git Agent pending tasks` | Summarize verified work, gaps, blockers and the next phase. Flag discrepancies. |
| `Review Git Agent Phase 05` | Compare the guide with source and tests. Report gaps with file references. |
| `Verify Git Agent Phase 05` | Run relevant checks and report acceptance evidence and skips. |
| `Complete missing Git Agent Phase 05 requirements` | Fix verified gaps, test and update the register. |
| `Run Git Agent regression tests` | Run affected suites, summarize failures and identify missing prerequisites. |
| `Review Git Agent security` | Review authorization, data isolation, redaction, untrusted input and approval enforcement. |
| `Sync Git Agent documentation` | Reconcile Markdown with verified behavior. Keep proposals and missing evidence explicit. |
| `Commit Git Agent changes locally` | Inspect the diff, stage only requested changes, verify and commit locally. Never push implicitly. |

Questions, progress, review, verification and test requests do not authorize implementation or documentation edits. Leave tracked files unchanged for those requests. Keep [AI phases](../IMPLEMENTATION_PLAN.md) and [Agent Knowledge phases](../AGENT_KNOWLEDGE.md#knowledge-roadmap) separate.

## Implementation rules

1. Read the relevant [status](IMPLEMENTATION_STATUS.md) row, linked phase guide and applicable sections of [requirements](REQUIREMENTS.md) and [architecture](ARCHITECTURE.md). Inspect existing code and tests before editing. Read only relevant references. Check predecessor evidence and report a missing prerequisite before starting dependent work.
2. Reuse shared System Agent infrastructure, UI components and services. Preserve Flask, LangGraph, BMF, MCP, PostgreSQL, ChromaDB, existing APIs, role IDs, chat history, checkpoint compatibility, logs and token accounting. Keep executable skills in reviewed source code. Include additive migrations and upgrade checks where needed.
3. Enforce authorization and project isolation on the backend. Use real backend records in production and isolated fixtures in tests. Keep credentials out of source, logs and model context. Require human approval for every Git or provider write. Preserve unrelated work. Do not commit or push without explicit instruction.
4. Add automated tests for changed behavior, including denial and failure paths. Run focused checks first, then affected regressions. For routing use `.venv/bin/python -m unittest tests.test_ai_domains` where configured. Check [chat](../../../scripts/check-ai-chat.sh), [storage](../../../scripts/check-ai-storage.sh) and [RAG](../../../scripts/check-ai-rag.sh) suites as relevant. Verify changed UI flows in a browser. Use isolated data and disposable repositories for write tests.
5. Fix failures within scope and rerun. Record evidence in the register and update relevant documentation. Mark Verified only when the guide and shared checks pass. Record missing dependencies, skipped required tests or unresolved failures as blockers. Never infer passing results from existing code or a previous run.
6. Report changes, verification results, outstanding issues and next phase concisely. Summarize long outputs. Avoid repeating the entire roadmap.
