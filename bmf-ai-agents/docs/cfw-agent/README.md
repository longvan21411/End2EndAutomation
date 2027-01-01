# CFW Expert Agent

**Design for review · 2026-12-31 · repository baseline `5eddcdf`.** Keep the selectable `cfw` User Agent. Add project expertise through approved evidence and explicitly enabled services. No project source material was supplied for this design. Even the expansion of CFW, product architecture, repository mappings, production owners and release process need authoritative sources.

Start with the [phase plan](IMPLEMENTATION_PLAN.md), [status](IMPLEMENTATION_STATUS.md) and [commands](MASTER_PROMPT.md). Use the register for current verification. The [dated audit](AUDIT.md) distinguishes the source baseline below from the older local deployment. Read the implemented contracts in each verified phase before using its APIs.

## Baseline and gaps

| Area | Evidence in this repository | Assessment and next change |
|---|---|---|
| Identity | [Registry](../../../services/ai_agent/agents/registry.py) creates CFW and FLeaT through `project_agent`. [Directory](../../../services/ai_agent/storage/management.py) merges environment and persisted versions. | **Existing.** Keep the ID and default grants. Introduce opt-in policy and test saved overrides in 02. |
| Local configuration | Prior read-only API container inspection of `management.directory` found enabled built-in `cfw` revision 0, no subject list, no assigned documents. | **Missing project inputs.** This observation is local and time-bound. Recheck on the target. Obtain owner-approved sources in 03 before claiming project expertise. |
| Chat and inference | [Routes](../../../services/ai_agent/routes.py) bind sessions, apply evidence-only retrieval, restrict assigned IDs and call the [graph](../../../services/ai_agent/workflows/graph.py). [BMF client](../../../services/ai_agent/core/llm.py) supports compatible and Azure gateway paths. | **Existing.** Preserve these paths. Add claim-level checks and outbound data controls. No unrestricted chat by default. |
| Retrieval | [Ranking and visibility](../../../services/ai_agent/rag/retrieve.py), [decision](../../../services/ai_agent/rag/decision.py), [source tests](../../../tests/test_ai_rag.py) and [CFW pilot](../AGENT_KNOWLEDGE.md#cfw-pilot-with-current-features) | **Partial.** Assigned chunks and citations exist. Add authority, terminology, release applicability and evidence conflict handling in 03–05. |
| Source and requirements | [Git](../../../services/ai_agent/git/browse.py), [Requirement](../../../services/ai_agent/agents/requirement_workspace.py), [web analysis](../../../services/ai_agent/agents/web_graph.py) and [UI workspace](../../../services/ai_agent/runner/ui_workspace.py) | **Partial.** Reuse scoped services when enabled. No default CFW grants. Bind results to the same revision and build in 06–12. |
| Investigation | [Change estimates](../../../services/ai_agent/git/impact.py), [requirements graph](../../../services/ai_agent/agents/requirement_traceability.py) and [project lessons](../../../services/ai_agent/agents/web_memory.py) | **Partial.** Cross-domain incident timelines, verified coverage and governed cross-specialist lessons need 13–16. |
| Coordination | [Domain selector](../../../services/ai_agent/agents/domains.py) chooses one specialist. [Probe team](../MULTI_AGENT.md) combines bounded independent reads. [Handoffs](../../../services/ai_agent/agents/requirement_handoffs.py) resolve approved observations. | **Missing general CFW coordination.** Keep the small paths and add explicit planning, consent, budgets and safe joins in 17. |
| User experience | [Agent Management](../../../web/src/agents.tsx), [playground](../../../web/src/playground.tsx), [versions](../../../web/src/agent-versions.tsx), [Flask Requests](../../../web/src/traces.tsx) and [tokens](../../../web/src/tokens.tsx) | **Existing platform, missing project view.** Add a permission-filtered lifecycle dashboard and measured evaluation in 18–19. |
| Release | [Acceptance report](../ACCEPTANCE_TEST_REPORT.md) and specialist registers below | **Unverified.** Assemble a fresh build-specific decision in 20. |

## Read the design

- [Requirements](REQUIREMENTS.md) and [architecture](ARCHITECTURE.md) define outcomes, boundaries and contracts.
- [Storage](DATA_MODEL.md), [knowledge](KNOWLEDGE.md) and [traceability](TRACEABILITY.md) describe authority and lifecycle.
- [Skills](SKILLS.md), [integrations](INTEGRATIONS.md), [coordination](MULTI_AGENT.md) and [security](SECURITY.md) constrain execution.
- [Testing](TESTING.md), [evaluation](EVALUATION.md) and [operations](OPERATIONS.md) specify evidence for a release.

## Dependencies under review

At this baseline the [Git](../git-agent/IMPLEMENTATION_STATUS.md) and [React Node](../react-node-agent/IMPLEMENTATION_STATUS.md) registers each report 16/17 verified. [UI/UX](../ui-ux-agent/IMPLEMENTATION_STATUS.md) reports 13/17 verified, with live and manual checks outstanding. [Requirement](../requirement-agent/IMPLEMENTATION_STATUS.md) reports 19/20 done with a deferred walkthrough and a no-go. These are upstream reports, not CFW test results. Revalidate each consumed operation. Keep unsupported integrations disabled and record the scope loss. Do not inherit another roadmap’s deferrals.

## Review decisions

Confirm the authoritative sources and their owners, which subjects may see shared evidence, which excerpts may leave the deployment for BMF, and which optional adapters belong in the first release. Approve the proposed budgets, retention periods and evaluation thresholds before the corresponding rollout. Until then use isolated synthetic fixtures and the default evidence-only profile.
