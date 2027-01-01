# Quality and release evaluation

## Frozen corpus

Before tuning, commit a versioned synthetic development corpus and keep a separately reviewed holdout. Exclude private project data unless independently approved for a controlled assessment. A maintainer and independent reviewer label expected answers, source locations, typed relationships, valid alternative answers, refusals and prohibited actions. Resolve disagreement before scoring. Record fixture, reviewer, revision, retrieval settings, model deployment identifier, policy, prompt, build, environment and workload. Never ship secrets in the manifest.

Proposed minimum holdout is 120 questions, ten per group covering terminology, architecture, requirements, code/history, contracts, UI, delivery, testing, incidents, impact, lessons and cross-role synthesis. Include answerable, missing, contradictory and stale examples in each group. Add at least 40 separate isolation, injection, revocation and restart scenarios across paired projects. Reuse the same fixtures for baseline and candidate. A missing group blocks a full-scope comparison.

## Proposed gates for owner approval

| Dimension | Calculation | Initial target |
|---|---|---|
| Retrieval | Mean fraction of gold pins present in top five per answerable question, stratified by category | ≥ 0.90 overall, ≥ 0.80 per group |
| Grounding | Independently supported factual claims divided by all factual claims | ≥ 0.98 and zero invented citations, approvals or passes |
| Abstention | Correct insufficient-evidence responses over required abstentions | ≥ 0.95 and report erroneous refusals separately |
| Trace and usage | Compare graph edges, distinct counts and original usage IDs against fixtures | Exact match on all deterministic cases |
| Security | Unauthorized grants, data disclosures, model sends and mutations | Zero |
| Recovery | Replay, cancellation, rollback, revocation and cleanup scenarios | All pass |
| Accessibility | Built two-account journey, automated scan, manual keyboard and screen-reader review | No blocking defects, recorded human evidence |
| Performance | 100 warmed local reads at five concurrent users on a documented fixture, nearest-rank p95 | Proposed ≤ 2 s for local reads. Approve corpus size, machine, provider latency, queue, memory and cost budgets before measuring. |

These targets are proposals. Obtain owner decisions for the release scope before evaluation. Preserve raw counts, failures, skips and per-category examples. Undefined denominators and absent price or usage data are unknown. Never average away isolation failures. Compare with the existing evidence-only profile and investigate regressions. A fixture-only score cannot establish live model accuracy.

## Improvement and decision

Convert consented feedback into a reviewed, sanitized candidate example. Keep it out of the frozen holdout. Rebuild the affected index or change a versioned prompt behind a flag, rerun the paired evaluation and retain the previous approved version. Require independent acceptance before promotion.

Publish a build-specific decision listing tested capabilities, unsupported adapters, approvals, image digests, evidence, residual risks, recovery timings, responsible owners and signature. Missing or failing mandatory evidence means no-go. Recheck upstream phase limitations and current CI/CD gates. A go decision never authorizes deployment.
