# React/Node.js Expert Agent implementation plan

This roadmap extends the React/Node.js System Agent (formerly React/Express). Its numbering is independent of [AI](../IMPLEMENTATION_PLAN.md), [Agent Knowledge](../AGENT_KNOWLEDGE.md) and [Git Agent](../git-agent/IMPLEMENTATION_PLAN.md) phases.

For the current release blockers see the [release review](RELEASE.md). Use the [short prompts](MASTER_PROMPT.md), [register](IMPLEMENTATION_STATUS.md), [requirements](REQUIREMENTS.md) and [architecture](ARCHITECTURE.md).

| Phase guide | Required outcome |
|---|---|
| [01 · Existing implementation audit and reusable architecture](phases/01.md) | A reproducible baseline and a shared extension contract |
| [02 · Agent identity, configuration and skill registry](phases/02.md) | Versioned grants with backward-compatible routing |
| [03 · Official knowledge management and versioning](phases/03.md) | Version-matched citations from approved documentation |
| [04 · Git Agent and repository integration](phases/04.md) | Scoped project profiles pinned to authorized commits |
| [05 · JavaScript/TypeScript AST and dependency analysis](phases/05.md) | A revision-specific symbol and dependency graph |
| [06 · React component, hooks and state analysis](phases/06.md) | Evidence-backed explanations of render behavior |
| [07 · Node.js and Express backend analysis](phases/07.md) | Server-side control flow and async findings |
| [08 · Frontend-to-backend request tracing](phases/08.md) | One navigable trace from user action to response rendering |
| [09 · Browser debugging and Playwright integration](phases/09.md) | Reproducible browser runs with sanitized runtime evidence |
| [10 · Automated code review and performance analysis](phases/10.md) | Ranked findings with reproducible evidence |
| [11 · Test generation and isolated execution](phases/11.md) | Generated tests with attributable execution results |
| [12 · Patch generation and verification](phases/12.md) | Reviewable diffs validated in disposable workspaces |
| [13 · Knowledge synchronization and lessons learned](phases/13.md) | Fresh knowledge and reviewed project memory |
| [14 · Agent Management UI and configuration](phases/14.md) | An accessible dashboard backed by real services |
| [15 · Monitoring, traceability and token reporting](phases/15.md) | Correlated execution evidence across existing dashboards |
| [16 · Human-approved code modifications](phases/16.md) | One explicitly authorized application of a verified proposal |
| [17 · Expert evaluation and production readiness](phases/17.md) | A reproducible release decision with measured quality |

## Sequencing

- **01–04** establish compatibility, policy, documentation and authorized project context.
- **05–08** establish static evidence before runtime inspection.
- **09–12** introduce isolated execution and verification. A proposed patch remains outside the managed tree.
- **13–15** maintain knowledge and integrate administration and monitoring. Instrument each capability when introduced.
- **16–17** prove approval enforcement and evaluate release readiness. Deployment remains a separate decision.

Verify in numeric order. Include migrations, backend permission checks, diagnostics and focused tests with the phase that first needs them. Follow the [verification rules](MASTER_PROMPT.md#verification-rules) for every row.
