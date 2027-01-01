# Agent architecture roadmap

The [UI/UX Expert roadmap](ui-ux-agent/IMPLEMENTATION_PLAN.md) tracks design review, knowledge, source analysis and controlled inspections. See the [register](ui-ux-agent/IMPLEMENTATION_STATUS.md) for the next phase.

The [React/Node.js Expert roadmap](react-node-agent/IMPLEMENTATION_PLAN.md) has its own 17 phases. Start with **Implement React Node Agent Phase 01**.

The separate [Git Agent Expert roadmap](git-agent/IMPLEMENTATION_PLAN.md) uses **Git Agent Phase NN** for its 17 phases.

For project knowledge and evaluation, see the separate [Agent Knowledge roadmap](AGENT_KNOWLEDGE.md#knowledge-roadmap).

These milestones track the agent work separately from the numbered AI implementation guides. Verify each row before starting the next.

| Phase | Requirement | Verification |
| --- | --- | --- |
| 1 | One source-controlled Python module per internal role | Registry module paths and imports |
| 2 | Typed step inputs, outputs and checkpoint state | Team contract tests |
| 3 | Role-specific skills and validated assistant profiles | Profile validation and denied probe tests |
| 4 | PostgreSQL snapshots and versioned sessions | Migration replay and profile version tests |
| 5 | Project history and document isolation | Project sources test across accounts |
| 6 | LangGraph routing, parallel reads, review, aggregation and approval | Team integration and restart tests |
| 7 | Agent Management with authorized edits | Managed profile permissions and revision conflicts |
| 8 | Chat selector and independent conversations | Agent boundaries and browser selection tests |
| 9 | General Assistant, CFW Agent and FLeaT Agent | Registry names, IDs and source defaults |
| 10 | Monitoring tied to registered roles and saved sessions | Monitoring API, retrieval, token, explorer and browser suites |
| 11 | Seven domain specialists | Routing, authorization, execution and metering tests |
| 12 | Bounded background execution | Scheduling, permission rechecks and model limits |
| 13 | Release checks and documentation | Run all affected suites and verify the deployed registry |

## Monitoring requirements

- Agent activity and Agent tokens read the system catalog returned by Flask. A registered role with no recorded executions must remain distinguishable from a measured zero-token call. Include the session's User Agent ID in workflow inspection.
- Flask requests and System logs use the original session binding and recorded events. Preserve event IDs, durations, outcomes, request links and workflow history.
- System status refreshes registered system and available user counts under the current account. Registration does not demonstrate provider health.
- Documents lists explicit assignments to visible, enabled projects for documents the caller can access. General Assistant uses the account's normal sources.
- Data Explorer includes the session's User Agent ID and pinned version in prompt flow. Legacy rows may have no version.
- The only usage ledger is ai_agent_token_usage. Aggregate by workflow, role or provider without writing extra usage rows for reports. Migration 014 adds indexes only.
