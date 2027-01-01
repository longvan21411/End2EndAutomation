# AI Phase 11 — Production readiness and acceptance

Start with the Dockerfile, observability package, tests and G1/G2 workflows.

## Implementation

Package the app, frontend and dependencies with persistent storage, health checks and non-root execution. Add low-cardinality Prometheus metrics for requests, latency, usage, retrieval, tools, workflows, approvals and availability. Review permissions, uploads, untrusted content, redaction, rate limits and retention. Extend existing quality gates with offline tests, builds, scanning and smoke checks. Document setup, migration, backup, recovery and troubleshooting.

## Verification

Run available unit, integration, UI and container checks with isolated data. Verify restart recovery, approvals, MCP, partial failures and existing services. Keep live BMF tests optional in CI. Write ACCEPTANCE_TEST_REPORT.md mapping all eight notebooks to modules, endpoints, tests, results and gaps. Separate passed, failed, skipped and blocked checks. Leave shared deployments unchanged unless requested.
