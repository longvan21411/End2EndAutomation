# Requirement Agent release assessment

**2026-12-30 · No-go. Independent review pending.** This engineering assessment does not authorize deployment. The user accepted Phase 17 for implementation progress with the manual accessibility walkthrough deferred. That evidence is still required for release.

## Candidate and scope

Working tree based on `07642d77a1d1867e6063dc4683070197f943706c`. Candidate source manifest SHA-256 is `bc525b70c3f19c2ffaa128ed5998da254118c72d45e7d264bf6a113587953b5a`. Recompute from the repository root with GNU tools.

```sh
find services observability web/src web/tests tests scripts -type f \( -name '*.py' -o -name '*.ts' -o -name '*.tsx' -o -name '*.css' -o -name '*.sql' -o -name '*.sh' -o -name '*.cjs' -o -name '*.json' \) -print0 | sort -z | xargs -0 sha256sum | sha256sum
```

Scope includes deterministic English document analysis, scoped workspace, author and reviewer baseline flow, exports, personal reports and explicit evidence retrieval. Specialist observations come from authorized inventories and Git reads. The evaluation used synthetic data, disposable local PostgreSQL and Chroma, fixture calls and headless Chromium on Linux. The Docker engine reported 12 CPUs and 16,618,491,904 bytes of memory. The production parser worker caps address space at 384 MiB, CPU at 10 seconds and output at 16 MiB. Exclude live provider quality, live screenshot interpretation, external writes and deployment from this assessment.

## Offline diagnostic

The [v1 scorer and labels](../../../tests/requirement_evaluation.py) have SHA-256 `aefbd2930ee0108f82d6ac959b8e98f35ac11f94663260b1f297fa0e7233a764`. The [proposed thresholds](EVALUATION.md#proposed-release-gates) were used for comparison only. No owner confirmation or independent holdout labels were available.

| Measure | Diagnostic result |
|---|---|
| Exact extraction | TXT, Markdown, DOCX, XLSX and JSON each matched 1 of 1. PDF matched 2 of 2. Seven predictions, precision and recall 100% on repeated versions of one clause. |
| Classification | Two examples. Functional, performance, system and stakeholder each matched 1 of 1. Macro F1 1.00. One unknown matched separately. |
| Quality | Five targeted checks for vague wording, missing actor, missing condition, unbounded threshold and untestable outcome each matched 1 of 1. No finding on one clean control. |
| Timing | In-process p95 14.25 ms across 20 sequential passes including fixture generation. No queue, workload, peak memory or pricing acceptance budget supplied. |

These small development controls cannot estimate accuracy on unseen documents. The same text occurs in every format. Quality checks target particular rules. The independent mixed-format holdout, complete per-class scoring, human provenance review and representative performance assessment remain open.

## Release gates and owners

- Product owner and QA must approve the rubric, thresholds and budgets before scoring the holdout. Resolve label disagreements and document missed conflicts, false positives and unknowns.
- Accessibility reviewer must complete the [manual keyboard and screen-reader walkthrough](WORKSPACE.md#manual-accessibility-walkthrough) on the release build. Automated axe and focus checks cover only part of this gate.
- Operations must confirm runtime capacity, recovery objectives, retention and costs for the intended workload. Keep unverified live integrations disabled.
- Independent reviewer must compare all evidence to the frozen scope and record identity, date, disagreements and decision. No reviewer signature has been supplied.

## Disablement and recovery

1. Stop new requests and workers for the affected scope. Disable the affected User Agent or remove Requirement grants in Agent Management. Remove specialist inventory access on suspected exposure. Confirm denied reads, exports and replay with a separately authenticated account.
2. Preserve protected backups of the database, original files and vector store from the same checkpoint. Keep existing grants, migration history, revision pins, invalidation triggers and usage records. Retain only sanitized request and trace IDs in incident notes.
3. Restore the last approved compatible application image. Phases 18 and 19 add no schema. For data damage restore a matched backup to isolated infrastructure first, reconcile the original files and rebuild search indexes when needed. Verify counts, ownership, stale references, revocation, approval replay and original ledger IDs before redirecting traffic.
4. Re-enable only the approved grants after the incident owner and independent reviewer accept the recovery evidence. Rollback and deployment require separate operator authorization.

## Candidate checks

The offline Docker build failed at Debian package installation with network access disabled. The standard local build completed in 101.79 s. Image `bmf-requirement-check:bc525b70` has ID `sha256:f838a21c66b41cb9ea1bc013e076e22349fd220eaf919a47f547d46ace5a6735`. No push or deployment occurred. Wall times include setup and cleanup where applicable. Suites ran concurrently on the same host.

| Check | Evidence |
|---|---|
| Built web journey | 1 passed in 16.3 s, 39.37 s including setup, using Chrome 148.0.7778.96 and the [workspace fixture](../../../web/tests/requirements.spec.ts). Includes separate accounts, report, export, stale edits, offline recovery, denial, mobile layout, focus, project switches and axe. |
| Chat and upgrade | `RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh` passed 69 tests plus one populated upgrade in 128.87 s. Includes domain dispatch, revocation and restart. |
| Storage | `bash scripts/check-ai-storage.sh` passed in 30.48 s. PostgreSQL data and Chroma retrieval survived service recreation. |
| Operator recovery | A disposable rehearsal using the [multi-role fixture](../../../tests/test_requirement_handoffs.py) passed in 1.38 s after setup. Disabled grants denied replay. Restoring the prior configuration restored access. A temporary migration creating a probe table then dividing by zero raised the expected database error. The transaction removed the probe. Normal migration succeeded with unchanged version, receipt, usage and migration counts. The original receipt replayed identically. Withdrawing the source removed the receipt. |
| Static checks | Ruff lint and format, TypeScript, Prettier, shell syntax, local file links and whitespace passed. |
| Isolated release | `bash scripts/check-ai-release.sh bmf-requirement-check:bc525b70` passed in 92.69 s. Verified the non-root API, smoke checks, cold backup and restore into a second Compose project, search, reindexing, approval replay and metrics. |
| Retrieval and Requirement workflows | `bash scripts/check-ai-rag.sh` passed 165 tests in 23 groups in 320.82 s. Covered the Phase 19 fresh-worker replay, quality and usage reconciliation, isolated projects, malformed inputs, hostile content, stale references, revocation and upgrade rollback. |
| Browser jobs | `bash scripts/check-browser-jobs.sh` passed 21 tests in 273.80 s with Chromium 148.0.7778.96. Included worker interruption, cancellation, retention, recovery, responsive layout and project access boundaries. |

The source manifest digest matched after the final run. Automated suites reported no required skips. The outstanding human and representative evaluation gates above remain unresolved.
