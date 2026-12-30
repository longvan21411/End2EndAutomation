# Evaluation and release evidence

## Reference corpus

Before tuning, freeze a versioned synthetic corpus, independent reviewer labels, rubric, allowed runtime configuration and acceptance thresholds. Keep a separate holdout set. Include each supported format, ambiguous wording, negation, multiple obligations, overlapping ranges, glossary variants, incompatible revisions, malicious document instructions and paired project fixtures. Record expected spans, tags, findings, graph edges, decisions and case outcomes. Resolve reviewer disagreement before scoring.

## Proposed release gates

These are initial planning targets. Confirm them with the project owner before evaluation. Record any revision with rationale before running the candidate.

| Area | Measurement and gate |
|---|---|
| Extraction | One-to-one match on reviewed source span and obligation. Precision and recall each at least 95%. Report results by format. |
| Classification | Macro F1 at least 0.90 across reviewed labels. Count missing predictions and show unknowns separately. |
| Quality | Precision and recall each at least 90% by finding type on labeled examples. No missed seeded blocking conflicts. |
| Provenance | All accepted claims resolve to permitted evidence. Zero invented commitments, approvals or unsupported passes. |
| Traceability | Exact expected edges, counts, stale states and coverage for every deterministic fixture. |
| Isolation | Zero unauthorized reads, writes, exports, cross-project leakage or self-approvals. |
| Reliability | No duplicate revisions or usage on replay. All required recovery, rollback and revocation checks pass. |
| Usability | Built web journeys and recorded manual keyboard and screen-reader checks pass. |
| Performance | Meet predeclared p95 latency, memory, queue and cost budgets for a named dataset, workload and environment. |

Precision is correct matches divided by predictions. Recall is correct matches divided by expected items. F1 is their harmonic mean. Count unmatched duplicate predictions as errors. Score missing predictions against nonempty expected sets as zero recall. Missing required fixture classes or an unevaluable metric block a decision. Preserve raw counts and stratified outcomes to expose weak formats.

## Regression matrix

Follow the [verification rules](MASTER_PROMPT.md#verification-rules). Run domain and chat checks for routing, RAG for ingestion and retrieval, storage for revisions and migration, browser jobs for controlled inspections and web build plus Playwright for UI changes. Phase 20 runs all affected suites and release checks on the same candidate. Record manual environment, assistive technology, reviewer, steps and observations.

Use fixtures for offline contracts. Require representative authorized evidence for any provider-dependent capability in release scope. Fixture results cannot establish live provider accuracy. Disable and disclose unverified optional capabilities. Never transfer private data or initiate live calls without authorization.

## Decision record

Record candidate revision, environment, corpus and rubric versions, thresholds, sample counts, measured results, skipped checks, known risks, remediation owners, rollback rehearsal, disablement instructions and independent sign-off. Verify safe rollback preserves historical grants, evidence and usage. A failing or missing required gate results in no-go and a Blocked register entry. A go decision does not itself authorize deployment.

## Diagnostic corpus v1

Freeze the six synthetic parser examples, extraction spans, classification examples, single-rule controls and labels in [the offline scorer](../../../tests/requirement_evaluation.py) with the candidate. Run `.venv/bin/python -m tests.requirement_evaluation`. Count an exact match by format, block ordinal, character boundaries and obligation. Score the union of classification tags per example and report unknown separately. Score finding IDs per example for the selected checks. Time 20 sequential in-process corpus passes and report nearest-rank p95 including fixture generation. The existing project tests supply separate deterministic assertions for paired accounts, glossary variants, negation, multi-clause text, conflicts, graphs, review decisions and case outcomes.

Use the proposed gates above only for diagnostics until owner confirmation. These examples are development controls. An independently labeled holdout, signed review and workload budgets remain necessary before a go decision. No live models or external integrations are included.
