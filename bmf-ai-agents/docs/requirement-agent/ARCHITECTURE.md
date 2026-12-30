# Requirement Agent architecture

## Existing integration points

The [dispatcher](../../../services/ai_agent/agents/domains.py) selects one permitted specialist. [Registry](../../../services/ai_agent/agents/registry.py), [skills](../../../services/ai_agent/agents/skills.py), [typed contracts](../../../services/ai_agent/agents/contracts.py) and [Agent Management](../AGENT_GROUPS.md#requirement-review) govern role exposure. Phase 02 uses the existing chat path and profile snapshots. Phase 03 adds [local knowledge actions](KNOWLEDGE.md#phase-03-operating-guide) under `/api/ai-agent/agents/<identifier>/requirements/knowledge` and [revision metadata](DATA_MODEL.md#phase-03-storage). Phase 04 adds [project profiles](KNOWLEDGE.md#phase-04-project-profiles) at the sibling `profile` resource and [session bindings](DATA_MODEL.md#phase-04-storage). Phase 05 adds [private document ingestion](EXTRACTION.md#phase-05-operating-guide) at the sibling `sources` resource and [source revisions](DATA_MODEL.md#phase-05-storage). Phase 06 adds [explicit extraction and draft review](EXTRACTION.md#phase-06-operating-guide) with [transactional coverage and history](DATA_MODEL.md#phase-06-storage). Phase 07 adds classification and normalization. Phase 08 adds [quality analysis and dismissal](QUALITY.md#phase-08-operating-guide) with [revision-scoped findings](DATA_MODEL.md#phase-08-storage).

The following operations use [immutable records and pinned inputs](DATA_MODEL.md#phase-09-storage). Paths are relative to the authenticated project requirements resource.

| Phase | Resources | Purpose |
|---|---|---|
| 09 | `conflicts` | [Compare selected revisions and dependency edges](QUALITY.md#phase-09-conflict-reports) |
| 10 | `clarifications`, `answers` | [Review questions and revise drafts](QUALITY.md#phase-10-clarifications) |
| 11 | `specifications`, `reviews`, `baselines` | [Share one packet with a named reviewer and freeze approved evidence](QUALITY.md#phase-11-specifications-and-baselines) |
| 12 | `stories`, `readiness` | [Derive criteria and review each story revision](QUALITY.md#phase-12-stories-and-criteria) |
| 13 | `links`, `traceability` | [Inspect current authorized edges](TRACEABILITY.md#phase-13-operating-guide) |
| 14 | `changes`, `change-decisions` | [Review impact before creating drafts](CHANGE_MANAGEMENT.md#phase-14-operating-guide) |
| 15 | `cases`, `case-reviews` | [Propose and review test plans](TRACEABILITY.md#phase-15-test-plans) |
| 16 | `compliance`, `verification` | [Inspect evidence by build](TRACEABILITY.md#phase-16-implementation-compliance) |
| 17 | `workspace`, `records`, `export` | [Use the Requirement workspace](WORKSPACE.md) |
| 18 | `report` | [Inspect personal project counts and ledger activity](WORKSPACE.md#phase-18-reporting) |
| 19 | `handoffs` | [Request approved specialist evidence](INTEGRATIONS.md#phase-19-operation) |

## Execution paths

1. Chat selects the assigned `requirement` role with `requirement_review`. Use the existing [retrieval](../RAG.md) and [model](../BMF.md) paths. Return cited analysis or clearly labeled advice. Chat text cannot invoke mutations.
2. Explicit workspace actions enter authenticated [Flask routes](../../../services/ai_agent/routes.py). Resolve the caller and active User Agent from server state. Check effective permission and ownership before loading a project resource. Validate typed inputs and bounded pagination.
3. For long jobs persist an authorized scope, input revisions, operation, idempotency key, deadline and budget. Recheck access before dispatch, on restart, before publication and on delivery. Publish results atomically or return partial evidence with gaps. Cancel expired work and remove staging data.
4. Store canonical versions and links in [PostgreSQL](DATA_MODEL.md). Keep retrieval indexes rebuildable. Save identifiers and versions in [workflow checkpoints](../WORKFLOWS.md). Exclude raw files, credentials and model prompts.
5. Return scoped results and original request and trace references. Reuse [monitoring](../OPERATIONS.md) and token accounting. Record outcomes, timings and counts without logging source text.

## Proposed API families

Use the existing API conventions under a proposed `/api/ai-agent/requirements` namespace. Confirm final routes in Phase 01. All operations include validated User Agent and project context.

| Resource | Reads | Explicit actions |
|---|---|---|
| profiles, sources | Effective rules, authorized revisions and locations | Save profile revision, stage, index, withdraw |
| items, versions, analyses | Draft, history, findings and coverage | Extract, edit, classify, analyze, clarify |
| reviews, baselines, changes | Review history, frozen members and impacts | Submit, approve, reject, withdraw, propose change |
| stories, links, cases, evidence | Acceptance criteria, graph and results | Generate drafts, confirm links, record evidence |
| jobs, reports, handoffs | Progress, trace, filtered summaries | Cancel, export, request approved evidence |

Return stable IDs, revision, state, citations, gaps and request ID. Require an expected revision for edits and an operation key for retryable writes. Reject mismatched retries and stale edits with a conflict. Use existing generic denial semantics for hidden resources. Validate unknown fields and limits before work. Use private, non-cacheable downloads with expiry and authorization on every read.

## Workspace

Extend Agent Management with Overview, Knowledge, Documents, Requirements, Quality, Clarifications, Stories, Traceability, Changes, Tests, Compliance, Reviews, Reports, Monitoring and Settings. Reuse existing navigation and permissions. Offer keyboard navigation, visible focus, accessible names and status messages, reflow and an equivalent table for graph views. Clear old results immediately on project changes or revocation. Discard late responses. Cover loading, empty, partial, stale, denied, offline and server failure states. Keep sensitive filters and drafts out of URLs and persistent browser storage.
