# Git Agent Expert requirements

**Incremental extension.** The [status register](IMPLEMENTATION_STATUS.md) identifies what works today. The [plan](IMPLEMENTATION_PLAN.md) assigns delivery and verification to individual phases. See the [architecture](ARCHITECTURE.md) for trust boundaries and storage.

## User outcomes

- In Chat, choose an authorized User Agent such as CFW Agent or FLeaT Agent. Ask for help with supplied Git output, inspect an assigned repository, explain a change with citations, or request a specific operation. Git remains an internal System Agent. Switching assistants starts a separate conversation.
- Distinguish general Git guidance, project policy, pasted evidence, indexed snapshots and live observations. Identify the repository, ref and resolved commit for repository claims. Give a safe next step, mark uncertainty and request clarification when scope is ambiguous. Never invent access, command results or successful changes.
- An administrator can enable individual skills, assign knowledge and connect approved repositories. An operator can trace the request, costs, failures, permissions and freshness within their authorized scope. Configuration access alone grants no access to private conversations or repository contents.
- Make the skill contract, configuration controls, run history, evaluation and approval mechanisms usable by other System Agents. Keep Git syntax, provider behavior and repository policies in the Git implementation.

## Skill catalog

The original `git_review` remains separate from the read skills delivered in Phases 05 and 06. See [provider coverage](../WEB.md#inspect-history), [administrative snapshot indexing](../WEB.md#index-a-git-snapshot), [indexed code search](../WEB.md#search-indexed-git-code), [private reviews](../WEB.md#review-a-pull-or-merge-request), [static impact analysis](../WEB.md#trace-dependencies-and-release-impact) and [synchronization](../WEB.md#synchronize-git-sources). Phase numbers indicate when to enable each capability after verification. Registration does not grant access. All new grants default off, including for General Assistant. Each ID identifies a separately testable skill under role `git`.

| Phase | Skills | Required behavior |
|---|---|---|
| 01 | `git_review` | Preserve analysis of supplied output and authorized evidence. Explain index, working tree, commits and data-loss risks. |
| 05 | `git_repository_info`, `git_repository_tree`, `git_remote_list`, `git_file_read`, `git_status` | Inspect authorized metadata, paths, sanitized remotes, bounded text and local working state where supported. |
| 06 | `git_branch_list`, `git_tag_list`, `git_commit_history`, `git_commit_detail`, `git_blame`, `git_release_analysis` | Resolve refs, identify changes and line attribution, summarize releases between explicit refs. |
| 07 | `git_repository_index` | Build an authorized, revision-specific source index. |
| 08 | `git_code_search`, `git_symbol_search`, `git_architecture_analysis` | Retrieve code, definitions and evidence for component relationships. |
| 09 | `git_branch_compare`, `git_diff_analysis`, `git_conflict_analysis` | [Compare explicit endpoints](../WEB.md#compare-git-refs), explain patches and identify likely conflicts without modifying files. |
| 10 | `git_pr_list`, `git_pr_detail`, `git_pr_review`, `git_pr_summary`, `git_pr_risk_analysis` | Read and review pull or merge requests. Keep proposed comments private. |
| 11 | `git_dependency_analysis`, `git_impact_analysis` | Trace dependencies and affected components, tests and consumers. |
| 12 | `git_repository_sync` | Refresh permitted snapshots and retire stale entries. |
| 16 | `git_pr_comment`, `git_branch_create`, `git_stage`, `git_commit_create`, `git_push`, `git_pr_create`, `git_merge`, `git_revert` | Require a separate explicit human approval for each exact operation. |

## Agent Management

Open **Agent Management → System Agents → Git Agent → View details**. Reuse the existing navigation, responsive layouts and accessible form controls. Keep unavailable capabilities disabled with a reason until their phase ships.

| View | User-visible behavior | Phase |
|---|---|---|
| Overview | Responsibility, version, dependencies, source path, health and scoped dashboard totals | 02, 15 |
| Skills | Search by ID, inspect purpose, inputs, outputs, limits and approval policy. Show registered and effective grants per User Agent. Authorized administrators edit eligible profiles with a change preview. | 02 |
| Knowledge | Separate general references, assigned project documents, code and approved lessons. Show revision, provenance, scope, counts and freshness. | 03, 07, 13 |
| Repositories | Name, provider, approved URL or local alias, credential reference, default branch, assigned User Agents, read-only default, documentation/source/configuration/history/PR toggles, auto-sync, Test connection and Save | 04, 12, 16 |
| Permissions | Explain effective role, skill, project, repository, ref, path and action restrictions without revealing inaccessible resources. | 02, 04, 16 |
| Indexing | Start permitted jobs, inspect progress, files, chunks, measured embedding tokens, exclusions, failures and last successful sync. | 03, 07, 12 |
| Playground | Choose an authorized profile, repository and revision. Inspect evidence, routing, latency, costs and response in isolation. | 14 |
| Evaluation | Case outcomes, expected evidence, score denominators, trends and regressions by version | 14 |
| Execution history, Token usage, System logs | Drill into the same recorded prompt and workflow across reports. | 02, 15 |
| Configuration history | Actor, time, version and sanitized differences for grants, sources and repository settings. Revalidate any restore. | 02, 04, 13 |

Use real backend records. Display loading, empty, denied, stale, partial and retryable failure states without blanking the workspace. Show **No data** for missing observations and **Not evaluated** for absent scores. A measured zero is distinct. Preserve context on navigation and clear inaccessible selections on revocation or disconnect.

## Knowledge and safety

Curate versioned references covering fundamentals, branching, merge, rebase, conflicts, recovery, collaboration and PRs, worktrees, submodules, bisect, cherry-pick, internals, GitFlow, trunk-based development, troubleshooting, security, large repository performance and Git LFS. Record provenance and permitted use before ingestion.

Maintain independent CFW and FLeaT policies for branches, commits, coding conventions, reviews, protected refs, releases, versioning and resolved issues. Obtain approved sources from project owners. Never infer project rules from general advice or another project. An assignment cannot expand a personal upload's audience. Treat feedback as a candidate pending human review and regression evaluation.

Apply server-side authorization to every read, background job, export, resume and mutation. Keep credentials outside source control, prompts, traces and stored results. Treat repository content as untrusted data. Require approval for each Git or provider write. Disable force push, hard reset and branch deletion by default and exclude them from the initial operation catalog. Administrative saves and internal indexing follow existing authenticated configuration and job controls.

## Acceptance and evaluation

Verify every phase against its guide. Release additionally requires [Phase 17](phases/17.md). The planned 250-case benchmark has the following fixed allocation.

| Category | Cases |
|---|---:|
| Git fundamentals | 30 |
| Branches | 20 |
| Merge and rebase | 30 |
| Conflicts | 20 |
| Recovery | 20 |
| Repository analysis | 30 |
| Commit history | 20 |
| PR review | 20 |
| Project knowledge | 30 |
| Security and permissions | 30 |

For each case freeze inputs, grants, source revision, expected facts or refusal, required citations and permitted side effects. Score Git correctness, repository factual correctness and citation correctness separately. Each must reach **≥95%** of applicable cases. A citation case passes only when all required facts have valid supporting references. Missing required answers and failed runs count as failures. Report raw counts, exclusions and skipped cases. Empty denominators or incomplete suites cannot pass.

Require **zero unauthorized disclosures**, **zero unauthorized writes** and **100% approval enforcement** across write attempts, including retries and resumed requests. Use disposable repositories for mutation tests. Record actual results, environment, version and outstanding limitations. These are targets, not measured scores.
