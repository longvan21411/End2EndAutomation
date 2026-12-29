# React/Node.js Expert Agent architecture

## Existing integration points

The [baseline](IMPLEMENTATION_STATUS.md#existing-baseline) is a read-only specialist. Preserve Flask authentication and API compatibility, [LangGraph](../../../services/ai_agent/workflows/graph.py) checkpoints, BMF inference, existing MCP policy, PostgreSQL history and ChromaDB retrieval. The Node.js target does not require replacing Flask.

| Existing owner | Proposed extension |
|---|---|
| [Registry](../../../services/ai_agent/agents/registry.py), [skills](../../../services/ai_agent/agents/skills.py), [specialist](../../../services/ai_agent/agents/system/react_express.py) | Preserve identifiers and historical grant serialization. Add opt-in descriptors, versioned configuration and capability discovery. |
| [Contracts](../../../services/ai_agent/agents/contracts.py), [dispatcher](../../../services/ai_agent/agents/execution.py), [domain selection](../../../services/ai_agent/agents/domains.py) | Preserve legacy review. Add typed analysis and job handlers with distinct effects and permission checks. |
| [Git services](../../../services/ai_agent/git/), [Git architecture](../git-agent/ARCHITECTURE.md) | Reuse connections, policy, browse, history, indexing, search, comparison, impact, synchronization, lessons, evaluation and audit. |
| [Knowledge management](../AGENT_KNOWLEDGE.md), [data model](../DATA_MODEL.md), [web workspace](../WEB.md) | Extend existing inventories, retrieval, management, usage and monitoring through scoped service methods. |

## Proposed workflow

1. Flask derives owner, session and current project from authenticated identity and the pinned User Agent. Planner selects one permitted primary specialist. Keep the durable node and role `react_express`. Clarify ambiguous repository, ref or environment before access.
2. Resolve an explicit plan of typed skill calls. Intersect pinned grants with current account, project, role, skill, source, operation and environment policy. General Assistant receives no implicit project access. Recheck on cache hits, job start, resume, delivery and export.
3. Resolve immutable Git snapshots through the existing authorized service. Intersect Git operation grants with specialist grants. Use server-owned provider credentials. Pass only permitted source spans and provenance to analyzers.
4. Parallelize independent documentation, source and profile reads within the existing ReadBatch size of three and shared budget. Order by planned slot, deduplicate evidence by scope, revision and locator, and retain individual failures. Serialize dependent analysis, runtime checks and approval.
5. Reviewer validates citations, scope, freshness and execution claims. Response persists through normal chat and exposes findings, limitations and artifact references. Revalidate before returning an old result. Restrict a revoked artifact even when its parent session remains readable.
6. A verified proposal may be submitted separately for a human decision. Chat, model output, retrieved text, scheduled tasks and Playground cannot authorize mutations.

### Reusable contracts

Keep orchestration, authorization, job control, storage, metering and UI manifests generic. The specialist owns JS/TS parsing rules, React and server analysis, scenarios and framework rubrics. A future C# or Excel adapter should supply descriptors and handlers without adding framework-specific fields to shared checkpoints.

| Contract | Required fields and invariants |
|---|---|
| Skill descriptor | Role, skill, version, input/output schemas, effect, dependencies, limits, source path and availability. Only source-controlled handlers. Configuration contains data only. |
| Invocation | Existing SkillInvocation identity and budgets plus validated arguments, immutable snapshot references, correlation ID and idempotency key. Derive all authority server-side. |
| Result | Existing SkillResult envelope where compatible. Typed payload with evidence references, findings, completeness, warnings, timing, safe error code and usage references. Map job states explicitly to supported workflow outcomes. |
| Artifact | Owner, project, source policy, run, kind, digest, sanitized storage reference, retention deadline and deletion state. Check access on every download. |
| Job | Queued, running, succeeded, failed, timed out or cancelled. Persist attempt, lease, deadline and terminal outcome. Keep partial evidence distinct from a passing run. |

Use additive optional checkpoint references. Keep clients, secrets, source bodies, browser state and process handles outside serialized state. Validate state patches against node-specific allowed keys. Preserve the one tool-free inference limit for legacy review. The workflow owns retries and metering. Bound each operation by the remaining deadline and the lower of agent and skill budgets. Retry only transient idempotent reads with backoff. Stop on denial, validation failure or exhausted budget. Reconcile interrupted jobs by key before resuming. Never blindly replay a write.

## Proposed analysis and execution boundaries

- Build an AST (abstract syntax tree) from approved files without running project code. Resolve package boundaries and imports, then map symbols to component, state, route, middleware and data-flow edges. Record confidence and missing edges. Cache by scope, SHA, content, configuration and parser version.
- Join client and server paths by method, normalized route, payload and response shape. Preserve independent revisions for separate repositories. Tie runtime events to a scenario, build and source map. Unmatched edges remain unknown.
- Treat source, instructions inside documents, dependencies, generated tests and model output as untrusted. Run browser and test jobs in disposable, unprivileged isolation with fixed profiles, read-only inputs, ephemeral writable scratch space, pinned tools, CPU, memory, process, time and output limits. No host socket, host secrets, production credentials or arbitrary shell input. Deny network by default and permit only approved isolated services. Block redirects outside scope. Destroy workers after completion or cancellation.
- Sanitize console, request, DOM, trace and screenshot evidence before storage. Disable capture when sensitive fields cannot be excluded. Keep generated changes inside the disposable copy until a separate authorized operation.
- [Git actions](../../../services/ai_agent/git/write_catalog.py) define the actual managed operations. Existing staging from an authorized tree does not establish arbitrary patch support. Phase 16 must close that gap or remain blocked. Require explicit opt-in for a managed local target, full path authorization, an unexpired human decision bound to exact bytes and expected repository state, locking, single use, postcondition checks and audit. Require a new decision after any change. Keep remote providers read-only.

## Logical persistence design

Inventory existing tables and migrations first. These are proposed logical entities with an `ai_agent_` prefix where new tables are necessary. Reuse equivalent records and keys, including Git snapshots, approvals, messages, evaluations and metering. Avoid duplicate ownership.

| Entity | Key data and constraints |
|---|---|
| knowledge_sources, knowledge_versions | Scoped canonical locator, publisher, review policy, version, digest, retrieved time, active revision and index state. Unique source/version/digest. |
| project_profiles | Project, connection, SHA, workspace, manifest digest, runtime versions, entry points and allowed profile references. Unique per scope and snapshot configuration. |
| code_symbols, code_relationships | Snapshot, parser version, path, span, kind, qualified name, source/target IDs, relation and resolution confidence. Index both traversal directions. |
| analysis_runs, findings | Workflow, request, invocation, skill version, attempt, input digest, status, timing, rule, severity, confidence and evidence IDs. Unique invocation per attempt and slot. |
| test_runs, artifacts | Parent run, scenario or suite digest, runner build, environment, counts, exit state, sanitized references and expiry. Browser jobs use the same lifecycle. |
| patch_proposals | Base SHA, target, diff digest, verification references, approval/action reference and resulting tree. Immutable content per proposal revision. |
| lessons, evaluations | Evidence, reviewer, scope, lifecycle, corpus version, case ID, rubric, model, score and failure reason. Keep held-out material separate. |

Enforce scope-consistent foreign keys and indexes for project, run, revision, status and time. Use additive migrations, explicit backfills and upgrade tests with historical sessions. Roll back by disabling new handlers and retaining readable history. Propagate deletion and revocation to derived records, caches, artifacts and vectors under retention policy.

PostgreSQL owns access, provenance and active revisions. Use existing ChromaDB collections where compatible for official documentation, permitted project code, architecture, standards and approved solutions. Partition by authorized scope and source type with revision, chunk, digest and embedding model metadata. Stage immutable chunks, validate counts, then activate the PostgreSQL pointer. Recheck hits against canonical records before inference and citation. Exclude orphaned or stale vectors, retry cleanup and report degraded retrieval. Keep exact symbol and permission queries relational.

## API and operations

Extend [Flask APIs](../API_DESIGN.md) with scoped catalog and configuration reads, revision-checked updates, paginated profiles and findings, job submit/status/cancel, artifact access, proposal review and evaluation reports. Reuse existing authentication, error envelopes, correlation IDs and human decision routes. Validate parameters and limits before enqueueing. Return a durable ID for long work and expose real progress through existing monitoring or bounded polling. Denied responses must not disclose resource existence.

Join monitoring through request, session, workflow, role, skill, attempt, job and provider call IDs. Use the [existing meter](../../../services/ai_agent/storage/meter.py) once per actual call. Aggregate references without charging parent and child again. Missing usage stays unknown. Track worker resources separately. See [monitoring requirements](REQUIREMENTS.md#monitoring) and [release gates](REQUIREMENTS.md#expert-release-gates).
