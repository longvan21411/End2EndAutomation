# UI/UX Expert Agent architecture

This is a target design. See [current evidence](IMPLEMENTATION_STATUS.md) and the [requirements](REQUIREMENTS.md). No new API, migration, grant or worker ships with this plan.

## Integration boundaries

| Existing entry point | Reuse and proposed extension |
|---|---|
| [Dispatcher](../../../services/ai_agent/agents/domains.py), [contracts](../../../services/ai_agent/agents/contracts.py), [registry](../../../services/ai_agent/agents/registry.py) and [skills](../../../services/ai_agent/agents/skills.py) | Add a source-controlled system module at `services/ai_agent/agents/system/ui_ux.py`. Keep the single primary Chat specialist. Use explicit authorized jobs for side effects. |
| [Flask routes](../../../services/ai_agent/routes.py), [workflows](../WORKFLOWS.md), [BMF](../BMF.md), [MCP](../MCP.md) | Reuse authentication, typed LangGraph state, trace and model invocation. Check modality support before vision or generation. Existing MCP policy governs any future connector. |
| [Git snapshots](../../../services/ai_agent/git/snapshots.py), [React profiles](../react-node-agent/PROJECT_PROFILES.md) | Resolve permitted paths at a pinned SHA. Reuse parsers and profile evidence without executing project scripts. Preserve `react_express` and `react_ui_review`. |
| [Official sources](../../../services/ai_agent/rag/official.py), [memory](../react-node-agent/PROJECT_MEMORY.md) | Generalize policy and provenance adapters for approved design sources. Keep project collections and deletion rules scoped. |
| [Browser broker](../../../services/ai_agent/runner/broker.py), [browser scenario](../react-node-agent/BROWSER_DEBUG.md) | Reuse job leases, pinned images and disposable networking. Add typed inspection scenarios separately. Current chat reproduction does not provide general browsing. |
| [Staging](../../../services/ai_agent/runner/staging.py), [Git actions](../../../services/ai_agent/git/actions.py) | Reuse approval and reconciliation patterns. Existing restricted reply patch support cannot apply general design changes. |
| [Monitoring](../../../services/ai_agent/agents/web_monitor.py), [evaluation](../../../services/ai_agent/git/evaluation.py) | Extract scoped projections and suite adapters where compatible. Preserve original events, usage ledger and suite identities. |

## Proposed flow

1. Flask resolves the caller, selected User Agent and effective project from server records. Intersect active role, skill, source, target, path and operation grants with deployment policy. Deny by default. Management, baseline approval, external processing, downloads and mutations need distinct permissions. Administrative access never implies unrestricted project content.
2. Planner classifies advice versus explicit audit. Advice uses supplied permitted evidence. For an audit, validate the immutable input and budget, persist the request once and queue a scoped job. A URL in Chat is untrusted text. Only use a server-approved target ID.
3. Fan out independent static checks and authorized capture within limits. Feed a single sanitized capture to compatible visual, accessibility and responsive checks. Run stateful journey steps in order. Treat DOM, documents, images and model output as untrusted data with no tool authority.
4. Aggregate by rule, state and component. Preserve contradictions and per-check failures. Reviewer validates citations and coverage. Response returns concise findings and authorized report links. Timeouts produce partial results with missing checks, never a pass.
5. A separate approval binds proposal digest, repository, SHA, paths, tests, expiry and actor. Delegate only supported tasks through [Phase 16](phases/16.md). Recheck all permissions before dispatch, publication, replay and reads. Reconcile an ambiguous mutation by operation ID before retrying.

Store only versioned references in checkpoints. Proposed state fields include `request_id`, `trace_id`, `assistant_id`, `project_id`, `policy_version`, `profile_version`, `revision`, `target_id`, `scenario_version`, `budget`, `job_ids`, `evidence_ids`, `finding_ids`, `coverage`, `errors`, `proposal_digest` and `approval_id`. Resolve authority afresh on resume. No raw media, prompts, credentials or browser sessions in state.

## Shared service contracts

Design adapters around capabilities. Keep UI rules and prompts in the specialist. Other System Agents can adopt the following interfaces with their own grants.

| Service | Request → result | Invariant |
|---|---|---|
| Knowledge | scoped query, allowed sources and versions → ranked excerpts with citations | Filter before retrieval and reauthorize before delivery. |
| Browser | target, scenario, viewport matrix and deadline → observations and artifact handles | Dedicated isolated runner, no user script, host mounts, persistent credentials or unrestricted egress. |
| Artifact | scoped bytes, media policy, classification and expiry → opaque handle and digest | Validate decoded size and type, redact before durable storage, encrypt, authorize every read and purge derivatives. |
| Visual analysis | sanitized handles, rubric and budget → structured claims with regions and confidence | No external transfer without explicit policy. Unsupported model returns unavailable. |
| Approval and handoff | immutable scope and digest → decision, operation and verified outcome | No inherited downstream privileges. One effect per approved operation. |
| Evaluation | frozen suite, subject versions and trials → per-case evidence and aggregate gates | Isolate fixtures, reports and usage from production analytics. |

Use a finite deadline and retry budget per stage. Retry only transient idempotent reads with bounded backoff. Do not blindly repeat billed calls or writes. Reject duplicate publication after lease loss. Cancellation and revocation stop further work and clean temporary resources.

## Proposed API

Under `/api/ai-agent/agents/{identifier}/ui-ux`, use existing owner and project guards. The identifier selects a User Agent. Validate strict typed payloads and resolve every child under its scoped parent.

| Method and relative resource | Behavior |
|---|---|
| GET `capabilities`, `profiles`, `design-system`, `knowledge` | Return allowed operations, sources, revisions and freshness. |
| POST `audits`, GET `audits` or `audits/{id}`, POST `audits/{id}/cancel` | Submit a pinned plan, page history, inspect progress or request cancellation. |
| GET `audits/{id}/findings`, `artifacts/{id}`, `audits/{id}/export` | Filter findings, stream protected media or download sanitized JSON or HTML reports. |
| POST `baselines`, `proposals`, `decisions`, `handoffs` | Validate current scope and immutable version. Require operation-specific authority. |
| GET `monitoring`, GET or POST `evaluations` | Scoped monitoring and authorized evaluation history or execution. |

Use idempotency keys bound to principal, project, operation and payload digest. Return the same job on replay, conflict on changed payload. Use 202 with job and trace IDs for queued work. Expose queued, running, partial, succeeded, failed, canceled and expired states. Use bounded cursor pages, stable ordering, opaque IDs, safe error codes and correlation IDs. Follow existing authentication and non-disclosure semantics. Distinguish invalid input, stale version, quota and unavailable dependency. No raw exception messages.

## Proposed data model

Inspect [existing storage](../DATA_MODEL.md) before adding migrations. The following are candidate logical records, consolidated where existing stores fit. All project records include an ID, owner and project scope, creator, timestamps and schema version. Use scoped foreign keys, unique version keys and indexes on scope, status and creation time. Preserve historical references on upgrades.

| Candidate PostgreSQL relation | Main fields and constraints | Phase |
|---|---|---|
| `ai_ui_project_profiles` | repository, revision, authorized path set digest, framework, themes, profile version | 04 |
| `ai_ui_design_systems`, `ai_ui_design_tokens`, `ai_ui_components` | profile, system version, theme, token name/value/alias, component variant, state and source location. Unique per version and semantic key. | 05 |
| `ai_ui_audits`, `ai_ui_findings` | profile, job, request digest, rubric, environment, coverage, finding fingerprint, evidence references, severity and disposition. Unique fingerprint per audit. | 06 |
| `ai_ui_screenshots` | audit, step, viewport, masking policy, protected handle, digest and expiry | 07 |
| `ai_ui_user_journeys` | profile, persona assumptions, ordered tasks, expected transitions and observed results | 10 |
| `ai_ui_visual_baselines`, `ai_ui_visual_diffs` | environment key, approved capture, reviewer, candidate, algorithm version, threshold and changed regions. One active baseline per key. | 11 |
| `ai_ui_design_proposals`, `ai_ui_design_decisions` | immutable specification, parent version, digest, referenced evidence, approval scope, actor, rationale, expiry and supersession | 12–13 |
| Shared evaluation storage first | suite, version, case, split, trial, grades, evidence and metrics. Consider `ai_ui_evaluations` only for demonstrated gaps. | 17 |

Reuse existing job, action, trace, conversation and token records by ID. Use additive versioned migrations, test populated upgrades, rollback and restore in disposable storage. Do not change existing grants during migration. Deploy readers before producers and disable new work before rollback.

PostgreSQL owns authorization and provenance. ChromaDB holds approved text embeddings with source ID, version, chunk, scope and embedding version. Keep public guidance separate from private collections. Publish only complete indexed versions. Invalidate retrieval immediately on deletion, then purge vectors, caches and dependent artifacts with retryable reconciliation. Store sanitized media in protected storage outside the web root. Serve through checked handles with private cache controls. Expired evidence is unavailable. Retain only permitted audit metadata under the configured retention policy.
