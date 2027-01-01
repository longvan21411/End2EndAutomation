# UI/UX Expert Agent architecture

This is a target design. See [current evidence](IMPLEMENTATION_STATUS.md) and the [requirements](REQUIREMENTS.md). The register identifies the implemented subset.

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

## Current source inspection

See [inspection contracts and limits](INSPECTION.md). Migrations 033 and 034 implement scoped profile records and consolidated reports. POST carries the authorized repository, optional pinned revision and prior profile identity. No unrestricted history listing is exposed.

The reviewed inspection scenario shares the existing job queue, lease and artifact digest. The job stores a profile ID, request correlation, build, observations and findings. Migration 035 keeps encrypted screenshots and masked references separately, keyed by an opaque handle and linked to the expiring job and profile. See [inspection permissions](INSPECTION.md#disposable-browser-inspection) and the [live verification gate](INSPECTION.md#live-verification-gate).

The [accessibility scenario](ACCESSIBILITY.md) authorizes `ui_accessibility_audit` independently from media analysis. It stores a bounded automated report under the existing job digest. Manual reviews reside in `ai_ui_accessibility_reviews` with cascading job retention and server-derived attribution. The response joins those records outside the digested artifact. Neither the scenario nor manual review calls BMF.

## Evaluation and proposal lifecycle

[Responsive and journey probes](EVALUATION.md) reuse the job artifact for versioned matrices and ordered synthetic observations. Evidence is validated against fixed contracts on return. The runner never forwards synthetic chat submissions. All additional views are limited to the current skill grants.

Migration 037 stores baseline decisions under a project, owner, repository and environment key. PostgreSQL serializes conditional append operations. The latest version identifies the baseline. Differences and overlays are transient and use only approved decrypted captures. Migration 038 stores immutable design versions and individual decisions. Preview rendering uses a fixed, network-disabled HTML template with separate digests for the specification and preview. Review and export revalidate access and provenance. The design service has no Git staging path.

## Monitoring and reporting

Open the UI/UX disclosure in Flask requests, System logs, Agent tokens, System status, Documents or Data Explorer. The retained Agent activity view uses the same disclosure and stays hidden in the sidebar. Use the Evidence project selector to narrow the report. When a workflow is in focus, clear Selected workflow only to include standalone audits. In System logs the current Information, Debug, Error and Unknown choices apply to the export. Export UI/UX logs rechecks access and downloads the current filtered page.

POST `/api/ai-agent/ui-ux/monitor` with view (activity, trace, logs, tokens, status, documents or explorer), optional project, workflow_id, levels and offset. Reports include the check time. The scope is the caller and an enabled User Agent with ui_review. Documents additionally require design search, knowledge access and assigned source IDs. Browser results require current repository, revision, scenario, build and media grants. The report examines up to 200 recent job candidates and 200 specialist events. It returns 20 rows per page or 10 sources. Inspect audit evidence opens the scoped workspace. Explorer uses the same projection and does not expose arbitrary table reads.

Use Plan a linked audit on a UI/UX workflow, then Start audit. Flask validates the optional X-AI-Workflow header against the caller, project and recorded UI/UX step. Replaying an operation cannot change its workflow. A standalone audit has no synthetic chat turn. Migration 041 adds nullable start time and workflow reference. The original submission request, step IDs, prompt sequence, message ID, job, result digest, findings count, review decisions and queue times correlate the evidence. Job duration excludes queue time. Older jobs without start times lack execution duration. Polls older than five minutes are stale.

Usage comes from provider and local ledger records. A workflow reference never adds another call. Project totals include chat calls and authorized vision requests from retained jobs in the report window. Document indexing stays separate. When no model calls were recorded the cost is zero. If a rate or usage is missing the estimate is unknown. To supply current USD rates set AI_UI_MODEL_RATES to a JSON object keyed by exact BMF deployment name with a two-number array of input and output rates per million tokens. This estimates usage at configured rates, without reconstructing historical invoices.
