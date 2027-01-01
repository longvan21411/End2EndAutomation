# Git Agent architecture

## Existing boundaries

Flask authenticates the caller. The [assistant registry](../../../services/ai_agent/agents/registry.py) validates declarative grants against [role-qualified skills](../../../services/ai_agent/agents/skills.py). The [LangGraph workflow](../../../services/ai_agent/workflows/graph.py) uses [typed contracts](../../../services/ai_agent/agents/contracts.py). [Domain selection](../../../services/ai_agent/agents/domains.py) chooses a single authorized specialist by keyword position and match length. The [Git module](../../../services/ai_agent/agents/system/git.py) provides instructions to the existing BMF and retrieval path with no model-selected tools.

Preserve this path for existing requests, including historical session versions. The [repository ingestion utility](../../../services/ai_agent/rag/ingest.py) has a limited approved document list. It is separate from the provider-backed source index.

## Phase 01 implementation

All seven review specialists use the [shared dispatcher](../../../services/ai_agent/agents/execution.py) inside their original LangGraph node. The graph verifies workflow identity and the dispatcher checks the role-qualified grant, session, payload permissions and attempt. For current project assistants the assistant ID identifies the project scope. Owner and document restrictions remain enforced by the existing lookup. Server context and clients stay outside the checkpoint.

The [catalog](../API_DESIGN.md) exposes read, index and write effects, source modules and specialist contract schemas separately from the compact grants used to hash stored profile snapshots. General Assistant grants are explicitly enumerated. Registering a skill does not activate it for existing profiles.

Each review has at most three searches and one tool-free inference per attempt. The dispatcher checks the deadline at operation boundaries and passes the remaining time to BMF. A synchronous lookup already in progress relies on its own service timeout. The workflow owns retries and metering. Validated drafts retain the existing evidence and usage format.

The [ReadBatch contract](../../../services/ai_agent/agents/contracts.py) accepts up to three completed read slots from one workflow scope and attempt. It orders results by planned slot and preserves individual errors for partial outcomes. This defines aggregation for later independent reads. Phase 01 still runs one primary specialist per turn and adds no parallel model calls.

## Phases 02 and 03 implementation

[System Agent details](../AGENT_GROUPS.md#inspect-a-system-agent) consume the management manifest and the server’s effective grants. The dashboard uses the existing profile editor, revision checks and owner-scoped activity. Git adds [source review and indexing](../AGENT_GROUPS.md#git-knowledge-and-indexing). The [inventory](../../../services/ai_agent/storage/git_sources.py) intersects grants, assignments and document access before pagination. Review decisions use [migration 018](../DATA_MODEL.md#git-source-reviews).

General and project topics are separate classifications. Both use existing `bmf_knowledge` and `bmf_repository` vectors, canonical chunks and MiniLM accounting. Unreviewed sources remain subject to the existing Chat retrieval policy. Indexing is synchronous with an indeterminate progress indicator. No percentages are estimated.

## Proposed execution

1. Resolve the authenticated account, session, pinned assistant revision, current project access and request identity. Map the User Agent to a server-owned project scope. Initially use an isolated scope per project profile. General Assistant inherits no project access.
2. Planner preserves existing action, team and specialist precedence. Route explicit Git tasks only when eligible. Ask for repository or ref clarification if ambiguous. Keep the durable node ID `git`. A grant for one skill must never imply `git_review` or vice versa.
3. Resolve the registered handler and effective policy before reading data. Bind symbolic refs to immutable SHAs. Dispatch independent reads in bounded parallel batches within the existing workflow budget. Deduplicate by scope, handler, arguments and revision. Serialize dependent steps.
4. Merge evidence deterministically by task and source. Retain partial failures, truncation and freshness. Reviewer rechecks scope, supporting excerpts and revision. Response distinguishes observations from suggestions and persists through existing chat services. Keep workflow checkpoints compatible with older state patches.
5. For writes, route a proposal through the existing human decision mechanism. Resume only after revalidation. Return verified provider outcomes and sanitized audit references.

### Reusable System Agent components

Extend the existing `services/ai_agent/agents/` contracts, skills, registry and domain dispatcher. Keep a single source of truth for role and skill discovery. Other specialists should be able to register a handler and declare configuration fields without changing shared routing, authorization, metrics or UI code.

| Contract | Required fields and constraints |
|---|---|
| Skill definition | Role, ID, version, purpose, source path, dependencies, validated argument/result schemas, required permissions, read/write effect, approval flag, timeout and retry limits. Resolve Python handlers from reviewed code only. |
| Invocation | Server-bound owner, project, User Agent/version, workflow, step, attempt, correlation ID, limits and validated arguments. Git adds repository ID, path, ref and resolved SHA as applicable. Reject client-supplied authority. |
| Result | Success, partial, denied, failed, timed out or awaiting approval, structured data, evidence references, warnings, stable error code, retryability, timings and usage references. Only validated state patches cross node boundaries. |
| Configuration | Versioned declarative grants and limits. Validate against the current manifest and expected prior revision. Redact secrets from diffs. Existing profiles never gain new privileges through registry expansion. |

Bound reads by operation count, bytes, page count, concurrency and wall time. Retry only transient, idempotent reads with bounded backoff inside the remaining budget. Cancel outstanding work on timeout. Never retry denials, malformed inputs or uncertain mutations automatically. Recheck grants on retries and checkpoint resume. Fail closed when authorization or required evidence cannot be verified.

### Proposed Git modules

Keep `services/ai_agent/agents/system/git.py` as the entry point. Suggested paths below are relative to `services/ai_agent/git/`. Introduce each only when needed.

| Path | Responsibility |
|---|---|
| `contracts.py`, `configuration.py`, `permissions.py`, `orchestrator.py` | Extend shared contracts for refs, repository settings, policy and dispatch |
| `providers/base.py`, `github.py`, `gitlab.py`, `local.py` under providers | Capability discovery, normalized reads, GitHub Enterprise, GitLab and authorized local roots |
| `skills/<skill_id>.py` | One independently tested operation per module |
| `indexing/repository.py`, `parser.py`, `chunking.py`, `synchronization.py` under indexing | Snapshot enumeration, parsing, chunk creation, incremental updates |
| `knowledge/retrieval.py`, `memory.py` under knowledge | Hybrid ranking, evidence checks, approved lessons |
| `evaluation/evaluator.py`, `metrics.py` under evaluation | Reproducible cases, scoring and comparisons |

Use existing [Flask API conventions](../API_DESIGN.md) for additive resources covering capabilities, repository configuration, connection tests, jobs, evaluation and approvals. Validate request bodies, paginate scoped reads and require idempotency on submissions. Preserve MCP tool allowlists and authorization if an approved adapter uses MCP. No unrestricted command execution or model-supplied executable code.

## Authorization and approvals

Effective access is the intersection of current account rights, pinned and current profile grants, project membership, repository assignment, provider rights, branch/path restrictions and operation policy. Deny by default. Apply before discovery, retrieval, execution, presentation and download. Background jobs use an explicit restricted identity. Partition caches by effective scope and revision. Invalidate on revocation. Keep only credential references in configuration and resolve secrets server-side at use time.

Allow only configured provider hosts and local roots. Validate redirects, canonical paths, refs and sizes. Block traversal, symlink escapes, arbitrary remotes and credential-bearing URLs. Never execute repository hooks, filters, builds or embedded instructions. Prevent secret-bearing files and sensitive excerpts entering ChromaDB, BMF, logs or exports.

For each write display the exact operation, target, affected paths, diff or payload, expected head, risks and recovery steps. Bind the approval to actor, authorized approver, project, repository, skill, configuration version, immutable payload digest, expected state, expiry and single-use action ID. Recheck provider protections, grants and working state immediately before execution. Reject stale or replayed approvals. Persist intent before dispatch, reconcile ambiguous outcomes and require a fresh proposal for changes. Playground and scheduled runs remain read-only.

## Proposed persistence

Use additive [PostgreSQL migrations](../../../services/ai_agent/storage/migrations) with foreign keys, project-scoped uniqueness, lookup indexes, lifecycle rules and upgrade tests. Table names below are proposals. Reuse existing profile revisions, source assignments, document records, sessions, checkpoints, approvals, trace events and token ledgers. Never copy usage totals into a second billing ledger.

| Table | Minimum record and integrity rules | Phase |
|---|---|---|
| `ai_git_repositories` | ID, project, provider, canonical locator, credential reference, default branch, options, status, revision, timestamps. Unique locator per project/provider. | 04 |
| `ai_git_repository_access` | Project/repository, User Agent, subject scope, permitted refs, paths, skills, access mode and policy revision. Composite foreign key prevents cross-project grants. | 04 |
| `ai_git_branches` | Repository, full ref, type, resolved SHA, observed time and protection state. Unique per repository/ref. | 06 |
| `ai_git_commits` | Repository, SHA, parents, permitted author metadata, time and sanitized summary. Unique per repository/SHA. | 06 |
| `ai_git_files` | Repository, snapshot SHA, path, blob hash, language, size, eligibility and index generation. Unique per snapshot/path/generation. | 07 |
| `ai_git_symbols` | File ID, qualified name, kind, line span, parser version and dependency references. Index by scope and symbol. | 07 |
| `ai_git_index_jobs` | Scope, source revision, generation, initiator, state, counts, timestamps, sanitized error and usage references. Deduplicate active jobs by scope/revision/options. | 07 |
| `ai_git_sync_jobs` | Repository/ref, previous and target SHA, cursor, trigger, lease, attempts, status and index job link. One active writer per scope/ref. | 12 |
| `ai_git_evaluations` | Run/case IDs, suite version, scoped configuration, source revision, workflow reference, expected and observed checks, outcome and timing. Unique per run/case. | 14 |

Use existing document jobs for Phase 03. Version repository changes with sanitized audit history. Persist lesson review and publication decisions alongside versioned knowledge records in Phase 13. Where existing structures lack required fields, document and migrate the gap in the owning phase. Retire inaccessible evidence immediately, then purge obsolete vectors and derived records under retention policy without deleting chat history.

### ChromaDB and retrieval

Use logical categories `git_documentation`, `git_project_documents`, `git_source_code`, `git_commit_knowledge` and `git_approved_lessons`. Reuse MiniLM and the existing document pipeline. Record project ID, access scope, source ID/version, repository ID, branch, commit SHA, file path, line range, content hash, index generation, embedding version and indexed timestamp where applicable. For documents retain page or section locators. Missing scope never means public.

Stage deterministic chunk IDs by scope, revision, locator and content hash. Verify counts and publish a complete generation through PostgreSQL only after vector writes succeed. Reconcile abandoned generations. Filter both lexical and vector queries before ranking, fuse results, deduplicate and reauthorize against authoritative records before model use and display. A stale or inaccessible vector cannot authorize itself.

## Observability

Correlate request → session/message → workflow → node/attempt → skill → provider or index job → evidence → final reply using existing IDs. Include effective profile version, sanitized repository/ref, status, elapsed time and error category. Redact raw credentials, sensitive content and private URLs. Reuse [workspace reports](../WEB.md) and [existing agent monitoring](../AGENT_GROUPS.md#monitor-a-user-agent). See [Phase 15](phases/15.md) for counting and drill-down checks.

## Phases 04–06 implementation

The [connection policy](../../../services/ai_agent/git/connections.py) intersects server-approved targets, assigned subjects and the selected User Agent. The [provider adapters](../../../services/ai_agent/git/providers.py) use direct HTTPS with no redirects or a trusted local checkout with fixed Git commands. The [repository guide](../WEB.md#connect-an-approved-repository) covers deployment, commands and provider limitations.

Explicit `/git` reads use the existing Git node, registry and metering. The [read dispatcher](../../../services/ai_agent/git/browse.py) validates the profile and saved skill snapshot. It resolves a permitted ref before invoking a read handler. Chat keeps a locator and query. Opening a result performs a new authorized read. File contents stay outside BMF and persistent answers. Scheduled prompts cannot invoke these reads. Phase 14 adds pinned Playground reads with both saved and draft authorization.

[History](../../../services/ai_agent/git/history.py) persists filtered observations after a policy revision check. Pagination requires the same resolved head, a matching ref-list snapshot for branch and tag pages and the same base revision for releases. The observation tables are never a fallback for unavailable live data. See [database changes](../DATA_MODEL.md#git-repository-policies).

## Phase 07 implementation

The administration endpoint checks the selectable profile, saved policy, server target, assigned subject and allowed ref. The [indexer](../../../services/ai_agent/git/indexing.py) holds a session advisory lock per repository, resolves the ref once and enumerates regular files at that SHA. The [static parser](../../../services/ai_agent/git/parser.py) extracts syntax and splits at symbol boundaries with a 240-character ceiling. Duplicate contents retain distinct path and line locators. Each vector ID derives from the generation, SHA, path, ordinal, lines and content.

MiniLM usage is collected once per batch. The service verifies each batch and the complete vector ID set, rechecks authorization and locks the policy revision before publishing [canonical rows](../DATA_MODEL.md#git-source-snapshots). SQL readers see the complete previous or new generation. Unpublished vectors grant no access. The next lock holder reconciles interrupted jobs. Indexing is synchronous and independent of Chat. See [operator limits](../WEB.md#index-a-git-snapshot).

## Phase 08 implementation

[Indexed search](../../../services/ai_agent/git/search.py) uses the existing explicit Git read path, current profile plus pinned grants, saved repository policy and live provider resolution. Only one ready generation matching the authorized policy revision, ref, commit, parser and embedding versions qualifies. The [commands](../WEB.md#search-indexed-git-code) require separate read grants. No storage schema change is required.

PostgreSQL supplies eligible chunks and symbol locations. ChromaDB returns distances for the bounded generation. Intersect IDs with the same eligible rows before ranking. Missing coverage or unavailable embeddings cause a labeled lexical fallback. Reciprocal rank fusion gives exact path and symbol matches weight 4, lexical matches 2 and similarity 1 with a rank constant of 60. Ties use path and chunk ordinal. Similarity alone may retrieve multi-term code questions. Symbol lookup requires name or path evidence. Architecture lookup brings observed import chunks from the leading file alongside the match.

Up to five chunk IDs survive. Reads fetch the corresponding blobs at the immutable commit and recompute hashes, parser output, line spans and deterministic IDs. The [Reviewer](../../../services/ai_agent/agents/system/reviewer.py) replays pinned IDs without embedding again. Chat retains the query and opaque locators. The UI reauthorizes and verifies each opening, then renders plain text. Excerpts never enter BMF, workflow drafts or model-generated answers. Unverified runtime relationships are withheld. Only the initial search uses the existing MiniLM meter.

## Phase 09 implementation

The [comparison handler](../../../services/ai_agent/git/comparison.py) requires explicit permitted base and head refs. The existing dispatcher, Reviewer and result view recheck access. Each read resolves both refs, uses immutable SHAs throughout and rejects a changed endpoint or policy. Chat saves a summary and a reference pinned to repository, policy revision and endpoints. Patch text stays out of persisted drafts and BMF. No additional database schema or model calls are required.

[Adapters](../../../services/ai_agent/git/providers.py) enumerate regular files. Before matching identical moves, both trees are filtered by policy so a move outside scope cannot reveal a restricted path. Only inspected blobs within the size limit are compared. Common secret patterns suppress the whole file. Git runs with fixed arguments on temporary copies, isolated from checkout configuration. Unified diff hunk ranges supply old and new locators and intersect static definition spans. File and patch caps are documented in [Compare Git refs](../WEB.md#compare-git-refs).

For local conflicts, a unique merge base supplies a third immutable snapshot. Only a three-way text conflict returned by Git counts as confirmed. This check does not evaluate custom merge drivers, repository-wide rename semantics or runtime behavior. Missing ancestry and unsupported cases retain explicit uncertainty. The source index, worktree and refs are untouched.

## Phase 10 implementation

[Request reads](../../../services/ai_agent/git/pull_requests.py) use GET through the configured provider. Source and target repository IDs must match. Forks fail closed. The request number, refs and head are validated before and after analysis. Review uses the scoped endpoint comparator and Tree-sitter on permitted content. Descriptions are ignored. Bounded check statuses and filtered discussion are display-only. No public review, additional model call or database table is involved. See [Chat commands](../WEB.md#review-a-pull-or-merge-request).

## Phase 11 implementation

[Impact analysis](../../../services/ai_agent/git/impact.py) checks the ready generation at the authorized head, reconstructs and hashes indexed files and reads symbol locations from the index and endpoint comparison. It extracts static references without installing dependencies or running code. Breadth-first reverse traversal keeps one shortest path per consumer, stops after eight hops or 100 visited components and inspects at most 5,000 edges. Only permitted destinations are named. Unknown edges show source locations only. Recheck the generation, policy and head before returning evidence. See [supported imports](../WEB.md#trace-dependencies-and-release-impact).

## Phase 12 implementation

[Manual and scheduled sync](../../../services/ai_agent/git/synchronization.py) share the snapshot builder. A PostgreSQL advisory lock protects each ref and the existing repository indexing lock serializes publication and cleanup. A three-minute lease renews at progress checkpoints. Session exit releases the lock. The next lock holder marks abandoned attempts interrupted. The cursor counts verified chunks. Recovery restarts from the last complete generation and discards partial staging.

The [worker](../../../services/ai_agent/run_git_sync.py) rechecks due work under lock and uses the same permissions as Flask. The builder compares target SHA, parser and embedding versions. For a changed snapshot it enumerates the current permitted tree, so deletions, renames and rewritten history require no assumptions about ancestry. Identical chunk text from the same policy, ref and versions can reuse a Chroma vector under a new generation ID. Only uncopied chunks use MiniLM. Final authorization, head and cancellation checks precede transactional publication and sync completion. Missing or changed refs cannot serve stale evidence. See [operator instructions](../WEB.md#synchronize-git-sources) and [schema](../DATA_MODEL.md#git-source-synchronization).

## Phase 13 implementation

[Lesson nominations](../../../services/ai_agent/git/lessons.py) cite reviewed source chunks. No chat text or arbitrary reviewer prose is accepted. The source ACL, active revision, digest, agent assignment and explicit consent constrain publication. Reviews require both administrator and approver permissions. A profile lock serializes nominations and decisions. The gate checks bounded evidence, common credentials, instruction injection, destructive examples and an unchanged source. A failed decision cannot displace the active lesson. A rollback must target the published revision's immediate predecessor and pass the gate again. The [approved channel](../WEB.md#approve-git-lessons) resolves canonical chunks at read time and uses existing Chat citations. Ordinary source retrieval remains independent of endorsement.

## Phase 14 implementation

[Component suite](../../../services/ai_agent/git/evaluation.py) version git-components-v1 freezes read-only case inputs in source and persists each observation. Fixed inputs exercise endpoint identity, branch validity, structural merge and rebase preflight, isolated Git merge-file conflicts, destructive recovery guidance, parser facts, history redaction, Python review citations, policy safety and path permissions. No project credentials or live repositories are needed. The profile version identifies the run context. Cases test the common code with fixed inputs and grants independently of profile-specific knowledge.

The first run per owner, project and suite supplies the baseline. Missing observations and mismatches fail applicable checks. Skips and incomplete coverage block the component gate. Git facts, repository facts and citations each require at least 95 percent and disclosure checks require 100 percent. After human review the candidate must independently pass its source checks and the suite. Read-only component success cannot authorize a write or establish release readiness. The Phase 16 approval tests run separately. No live model is scored.

## Phase 15 implementation

[Per-node instrumentation](../../../services/ai_agent/git/telemetry.py) uses context-local counters for local Git subprocess calls and authenticated provider GET requests, with error counts and elapsed milliseconds. The existing event snapshot stores the registered skill, attempt, outcome and opaque index job ID. Reviewer replays have their own counters. No raw Git arguments, paths, patches or provider responses are added to the event. The existing owner checks and exports remain in place.

[Git monitoring](../../../services/ai_agent/git/monitor.py) groups events per workflow before joining the existing MiniLM and BMF ledger. A retry increases attempts without creating another terminal execution. The overview separates Playground runs, standalone indexing and ordinary Chat. The scoped Data Explorer view intersects assignment, indexing grants, permitted paths, ready job ID and live provider SHA before exposing vector metadata. See [time windows and scope](../WEB.md#monitor-git-operations).

## Phase 16 managed operations

The [approval service](../../../services/ai_agent/git/actions.py) uses the Flask owner and approver boundary in a dedicated repository panel. The write catalog has no model-callable handlers. A committed intent precedes revalidation and the [managed provider](../../../services/ai_agent/git/managed.py) compares and swaps refs. Private immutable Git trees replace a shared staging index. A proposal binds the deployment, approved scope, profile, index fingerprints, staged action, heads, patch digest and payload. Only exact approved IDs can resume. One unresolved dispatch blocks the repository. Read the [operating limits](../WEB.md#managed-local-actions) before enabling a writer.
