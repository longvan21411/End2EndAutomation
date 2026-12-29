# React/Node.js Expert Agent implementation status

**0 of 17 phases verified.** This is the initial documentation register. No expert implementation or benchmark run is claimed.

## Existing baseline

- [React/Express v1](../../../services/ai_agent/agents/system/react_express.py) supplies the role `react_express` with `web_review`. It prompts BMF to examine state, effects, requests, middleware and responses and suggest a regression test. Its matcher recognizes React, JSX, TSX and specific Express terms. A standalone Node.js request has no dedicated match here.
- [Selection](../../../services/ai_agent/agents/domains.py) checks assistant grants and chooses one primary specialist. The [dispatcher](../../../services/ai_agent/agents/execution.py) bounds searches and tool-free inference. Authorized document retrieval can support an answer. This path has no browser, test runner, live repository inspection or patch handler.
- [Domain tests](../../../tests/test_ai_domains.py), [System Agent details](../AGENT_GROUPS.md#inspect-a-system-agent) and [Git capabilities](../git-agent/IMPLEMENTATION_STATUS.md) are reuse candidates. Their status does not verify this roadmap. Check Git release blockers before depending on a deployment.
- The [web workspace](../../../web/package.json) uses React, TypeScript, Vite and Playwright. The application API remains Flask. Node.js and Express projects are analysis targets.

## Phase register

Follow the [plan](IMPLEMENTATION_PLAN.md) and [verification rules](MASTER_PROMPT.md#verification-rules). Use Pending, In progress, Blocked or Verified. Update the count and reopen invalidated rows when evidence changes.

| Guide | Status | Evidence or blocker |
|---|---|---|
| [01 · Existing implementation audit and reusable architecture](phases/01.md) | Pending | — |
| [02 · Agent identity, configuration and skill registry](phases/02.md) | Pending | — |
| [03 · Official knowledge management and versioning](phases/03.md) | Pending | — |
| [04 · Git Agent and repository integration](phases/04.md) | Pending | — |
| [05 · JavaScript/TypeScript AST and dependency analysis](phases/05.md) | Pending | — |
| [06 · React component, hooks and state analysis](phases/06.md) | Pending | — |
| [07 · Node.js and Express backend analysis](phases/07.md) | Pending | — |
| [08 · Frontend-to-backend request tracing](phases/08.md) | Pending | — |
| [09 · Browser debugging and Playwright integration](phases/09.md) | Pending | — |
| [10 · Automated code review and performance analysis](phases/10.md) | Pending | — |
| [11 · Test generation and isolated execution](phases/11.md) | Pending | — |
| [12 · Patch generation and verification](phases/12.md) | Pending | — |
| [13 · Knowledge synchronization and lessons learned](phases/13.md) | Pending | — |
| [14 · Agent Management UI and configuration](phases/14.md) | Pending | — |
| [15 · Monitoring, traceability and token reporting](phases/15.md) | Pending | — |
| [16 · Human-approved code modifications](phases/16.md) | Pending | — |
| [17 · Expert evaluation and production readiness](phases/17.md) | Pending | — |

## Evidence format

For each phase record date, revision or working tree, delivered scope, commands, environment, pass/fail/skip counts, denial and recovery checks, remaining risks and links to sanitized evidence. Name the missing prerequisite and next recovery action for a blocked row.
