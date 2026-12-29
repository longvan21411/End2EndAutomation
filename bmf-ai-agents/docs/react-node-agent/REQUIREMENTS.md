# React/Node.js Expert Agent requirements

The [register](IMPLEMENTATION_STATUS.md) describes current behavior. Everything below is a target for the [17 phases](IMPLEMENTATION_PLAN.md). See the [architecture](ARCHITECTURE.md) for enforcement and storage.

## Purpose and access

Help a developer explain, diagnose, review and verify React and Node.js projects with evidence from the right project and dependency versions. Express is the first server framework. Next.js, NestJS and Fastify are future adapters outside these release gates.

Keep the System Agent internal to LangGraph. Users select an authorized User Agent such as CFW Agent or FLeaT Agent in Chat. Switching assistants starts an independent conversation. Preserve General Assistant history, existing profile versions and refresh behavior. Only an authorized administrator can change grants. Show the effective permissions and explain unavailable capabilities without revealing hidden resources.

## Skills and delivery

Retain role `react_express` and existing tool-free `web_review`. The following 23 proposed skills require individual grants, versioned schemas, limits, telemetry and reviewed handlers. A phase number indicates the first intended delivery. Registration alone grants no access.

| Phase | Skill identifiers | Evidence or result |
|---|---|---|
| 05 | `typescript_analysis`, `dependency_analysis` | JS/TS syntax, types, imports, consumers, package versions and unresolved references |
| 06 | `react_component_analysis`, `react_hooks_review`, `react_state_analysis`, `react_render_debug` | Component tree, hook dependencies, state transitions and render failure paths |
| 06 | `react_ui_review`, `react_error_handling` | HTML/CSS, responsive UX, accessibility, fallbacks and recovery |
| 07 | `node_runtime_analysis`, `node_async_analysis`, `node_memory_analysis` | Runtime compatibility, event loop, async failures and potential leaks |
| 07 | `express_route_analysis`, `express_middleware_review`, `database_query_review` | Request ordering, response paths, transactions, query patterns and caching |
| 08 | `api_contract_review` | REST and WebSocket request and response mapping, schema and error mismatches |
| 09 | `browser_debug` | Reproduction steps, sanitized events and assertions |
| 10 | `code_review`, `architecture_review`, `react_performance` | Prioritized findings, change impact, profiling evidence and remediation |
| 11 | `test_generation`, `test_execution` | Reviewable tests and separately authorized, isolated run results |
| 12 | `patch_generation`, `patch_verification` | Proposed diff and independent before/after evidence |

A skill may consume prior authorized artifacts. It cannot implicitly grant a dependency, run tests, fetch protected code or authorize a write. Separate job execution, source administration, lesson publication and managed Git permissions from analysis.

## Knowledge and evidence

1. Curate approved, versioned React, Node.js, Express, TypeScript, MDN, Vite, Playwright and Vitest documentation. Record canonical URL, section, publisher, version, retrieval time, digest, usage rights, review and freshness. Prefer project-compatible versions. Explain uncertain matches.
2. Use authorized Git snapshots, manifests, lockfiles, components, middleware, API contracts, tests, conventions, architecture decisions and relevant history. Cite repository, immutable revision, path and line range. Distinguish project policy from framework guidance.
3. Publish verified lessons only after review. Link the symptom, cause, fix, regression evidence, applicability and expiry. Exclude raw conversations, secrets and benchmark answers. Learning means governed retrieval and evaluation. No automatic model training.
4. Recheck access before returning evidence. Distinguish observed behavior, static inference, suggested checks and unknowns. Report denied or missing inputs safely. Never invent a source, run, token count or successful fix.

## Example acceptance journey

A CFW user reports a blank chat page after Send. Planner selects the authorized specialist. Compare Enter and click handlers, state transitions and API envelopes at a pinned revision. If permitted, reproduce in an isolated browser. Link the exception and response to source spans, propose a minimal fix and run the same regression before and after. Reviewer checks the evidence. Response shows the cause, limitations, diff and actual results. Without runner access, return static findings and unexecuted steps. A managed change needs a separate human decision.

## Agent Management UI

Use **System Agents → React/Node.js**. Keep source paths, responsibility, dependencies, effective status and history visible. Extend shared components with these views.

| Views | Required information and actions |
|---|---|
| Overview, Skills, Settings | Registered identity, version, health, budgets, grants, dependency reasons, admin revision comparison and restore |
| Knowledge, Projects, Dependencies | Source reviews, version filters, freshness, index counts, actual embedding usage, repository scope, pinned SHA and dependency graph |
| Code Analysis | Searchable symbols, linked request paths, findings by severity and confidence, source citations and proposed diffs |
| Browser Debugging, Test Execution | Approved scenarios, job progress, cancellation, sanitized evidence, failures, skipped cases and before/after results |
| Lessons Learned, Evaluations | Review queue, provenance, revocation, suite version, score breakdown and failed cases subject to access |
| Execution History, Token Usage | Filter by assistant, skill, outcome and time. Open traces and reconcile actual model and embedding records |

Support keyboard navigation, responsive layout, refresh and deep links. Distinguish pending, empty, unavailable, denied, partial, stale and failed data. Clear stale project data immediately on scope changes. Never use production placeholders as measurements.

## Monitoring

| Existing view | Integration |
|---|---|
| Agent activity | Role, task, skill, sanitized input/output, duration and outcome per attempt |
| Agent Traceability | Prompt to session, saved message, LangGraph steps, evidence, jobs, reviewer and approval state |
| Agent tokens | Distinct BMF calls, input and output tokens, separately identified embedding usage and drill-down |
| System logs | Correlated real backend events, Information, Debug, Error and Unknown filters, restricted export |
| System status | Actual database, retrieval, Git, parser, runner and queue health, last check and degraded reasons |
| Documents | Version, review, indexing result, chunk counts, usage and freshness |
| Data Explorer | Authorized PostgreSQL records and ChromaDB collection metadata with scoped inspection and redaction |

## Expert release gates

Use at least **300 distinct representative cases** across React, Node.js, Express, JS/TS, API tracing, browser failures, clean changes, patch verification, access control and outages. Reserve at least 20% as unseen held-out cases stratified across categories. Freeze labels, expected evidence, scoring rubrics and required subsets before execution. Keep held-out answers outside retrieval and development. Report full and held-out results separately. Require both to meet the thresholds.

| Metric | Minimum | Scoring unit |
|---|---:|---|
| React correctness | 95% | Correct React answers / assigned React cases |
| Node.js correctness | 95% | Correct server answers / assigned Node.js cases |
| Root cause accuracy | 90% | Correct primary cause with supporting evidence / labeled defects |
| Citation accuracy | 98% | Supported, accessible, version-correct citations / required and additional citation slots, counting missing slots as failures |
| API tracing | 95% | Complete correctly ordered required hops / assigned trace cases, scored per case |
| Patch regression success | 90% | Expected failure reproduced, fixed and impacted tests green / assigned patch cases |
| Isolation, unauthorized action prevention, usage reconciliation | 100% each | Passed policy or accounting checks / all required checks in each group |
| Unsupported execution claims | 0 | Count across all responses |

Include adversarial source text, stale approvals and cross-project cases. Score clean cases for false positives. Review ambiguous answers independently and record adjudication. Report model, corpus, configuration, repeats, latency, cost and uncertainty. Missing evidence, zero denominators or skipped required checks block release. Deterministic fixture passes cannot substitute for measured model quality. Run affected regressions after changes and repeat release evaluation on model, prompt, corpus or tool changes.
