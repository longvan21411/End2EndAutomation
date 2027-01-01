# Phase 01 compatibility audit

This snapshot describes the working tree based on `508f7bd`, including the local Git Agent changes. It covers the current review path. Later phases must preserve its behavior for pinned profiles. See the [register](IMPLEMENTATION_STATUS.md) for test evidence and [architecture](ARCHITECTURE.md) for proposed contracts.

## Trace of a review

1. Flask [session and chat routes](../../../services/ai_agent/routes.py) authenticate the owner, resolve the session's assistant and configuration version, validate the payload and restore scoped history. The current General profile grants `react_express/web_review`. The pre-specialist `ORIGINAL_GENERAL` and default CFW profile lack this grant. Denying the specialist can still allow another authorized chat route.
2. The [planner](../../../services/ai_agent/agents/system/planner.py) handles explicit Git requests, team tasks and personal retrieval before ordinary specialist selection. [Domain selection](../../../services/ai_agent/agents/domains.py) filters by grant and chooses the earliest match, preferring longer matches at the same position. “GitLab CI for React” selects CI/CD. “React build in GitLab CI” selects React/Express.
3. [LangGraph](../../../services/ai_agent/workflows/graph.py) executes plan_turn → react_express → review → response. The specialist gets an AgentInput bound to the workflow and invokes [dispatch](../../../services/ai_agent/agents/execution.py) with `web_review`. It checks session, skill, payload and attempt, limits retrieval to the remaining search budget and permits one inference with an empty tool set per attempt.
4. [Retrieval policy](../../../services/ai_agent/rag/decision.py) uses authorized evidence. Required documents with no matches produce a local insufficient-evidence response without BMF. An exhausted deadline or search budget returns a timeout. With documents disabled the specialist can analyze supplied text directly.
5. The graph stages the draft in `ai_workflows`. The [specialist state patch](../../../services/ai_agent/agents/contracts.py) permits only `evidence` and `searches_left`. PostgresSaver uses the workflow ID as thread ID. Plan, specialist and session stay in state. Reviewer and response complete the turn and history is read from the owner-scoped session.
6. [Metering](../../../services/ai_agent/storage/meter.py) captures provider metadata per call in `ai_agent_token_usage`. A step without inference can have a zero-token step row. Count provider records separately. Replaying the same idempotency key returns the saved workflow without repeating dispatch, messages or provider usage.

## Compatibility matrix

| Area | Reuse today | Extension or gap |
|---|---|---|
| Identity and policy | [Registry](../../../services/ai_agent/agents/registry.py), [role-qualified skills](../../../services/ai_agent/agents/skills.py), pinned snapshots and explicit grants | Phase 02 adds Node.js routing and opt-in descriptors. Preserve `react_express`, `web_review` and grant serialization. |
| Management | [Management service](../../../services/ai_agent/storage/management.py) and [UI](../../../web/src/agents.tsx) expose System Agent details, effective grants and dependencies. | Phase 14 adds analysis, jobs and project views. The browser cannot grant itself access. |
| Documentation | Scoped retrieval, canonical documents, MiniLM and ChromaDB | Phases 03 and 13 require version selection, freshness, review and lesson provenance. |
| Repository | Flask routes under `/api/ai-agent/agents/<identifier>/git` expose repositories, pin, repositories/read and index status. [Browse](../../../services/ai_agent/git/browse.py) resolves permitted operations. | Phase 04 must reuse subject, project, skill, ref and path checks before supplying snapshots. Generic review grants confer no Git access. |
| Static analysis | [Git parser](../../../services/ai_agent/git/parser.py), [impact](../../../services/ai_agent/git/impact.py), search and comparisons | Phases 05–08 and 10 need JS/TS semantics, component and route graphs, cross-boundary evidence and performance findings. |
| Runtime and patches | Existing project Playwright tests and managed Git actions | Phases 09, 11 and 12 need an isolated worker, artifact policy and diff verification. Phase 16 needs exact-patch authorization. No such capability is exposed by web_review. |
| Operations | Workflow history, role events, meter and Git evaluation patterns | Phases 15 and 17 add job correlation, specialist benchmarks and release evidence. |

## Ownership and adapter decisions

- Flask owns subject resolution and authorization. Server-side BMF and MCP clients retain their configured credentials. [Git connections](../../../services/ai_agent/git/connections.py) store approved configuration and credential aliases. [Provider adapters](../../../services/ai_agent/git/providers.py) resolve remote tokens server-side. Never put credentials in model inputs, manifests, state or artifacts.
- PostgreSQL owns configuration, messages, workflows, checkpoints, usage and source provenance. ChromaDB serves derived vectors. Git providers own the source tree. Analysis accepts scoped, immutable excerpts and returns typed findings and evidence references. It cannot expand repository permissions or launch a process.
- Future artifact storage owns sanitized bytes and expiry. PostgreSQL holds scope, digest and metadata. A job broker owns isolated execution, deadlines, cancellation and cleanup. It accepts approved profile IDs and scoped inputs, returns job and artifact IDs, and has no managed write authority. Shared orchestration owns retries, review and accounting.
- **No Phase 01 migration.** Existing review inputs, state keys, usage rows and profiles are sufficient. Introduce additive persistence only with the first consuming phase after checking existing tables. Keep old checkpoints readable and leave grant hashes unchanged.

## Regression fixtures

[Domain tests](../../../tests/test_ai_domains.py) exercise the same invocation/result contract for React/Express and CI/CD. Routing fixtures cover overlapping Git terms and explicit Git commands. Denial fixtures use CFW and original General, expired time, zero searches and empty retrieval. The PostgreSQL replay test uses a real Flask test client and LangGraph saver with a simulated BMF response. It checks the session version, persisted messages, checkpoint fields and provider row after replay. This verifies orchestration and accounting independently of model quality.
