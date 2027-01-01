# Requirement Expert Agent requirements

These are proposed acceptance contracts. The [register](IMPLEMENTATION_STATUS.md) is the source of implementation status.

## R1

**Identity and access, 01–02.** Register an internal specialist with explicit User Agent assignment. Preserve existing profiles. Check account, project, enabled profile, skill, resource and action on each request, resume, download and export. No cross-project names, counts, snippets or inference from error responses.

## R2

**Knowledge, 03–04.** Bind advice to reviewed, accessible [guidance and profiles](KNOWLEDGE.md). Distinguish supplied facts, cited evidence, assumptions and recommendations. Report gaps and conflicts.

## R3

**Capture, 05–07.** Preserve source wording, revision, location and extraction coverage through [ingestion](EXTRACTION.md), splitting, normalization and classification. Changes create reviewable versions. Reject unsafe or unsupported inputs explicitly.

## R4

**Quality, 08–10.** Explain findings with a rule, location, severity and proposed correction. Record unresolved questions, human answers and dismissal rationale. Recompute affected checks after a change.

## R5

**Specification, 11–12.** Produce business requirements, software specifications, stories and measurable criteria. Require independent human approval for baselines. Preserve draft history and prevent unsupported assumptions from becoming commitments. See [quality rules](QUALITY.md).

## R6

**Traceability and change, 13–14.** Maintain [bidirectional links](TRACEABILITY.md) and [reviewed changes](CHANGE_MANAGEMENT.md) between exact versions. Bound traversal and indicate incomplete views.

## R7

**Testing and evidence, 15–16.** Distinguish suggested test cases, executed results and approved verification. Require an observable expected result and matching build evidence. Missing evidence must remain visible.

## R8

**Workspace, 17–18.** Provide accessible project workflows, filtered exports and traceable reports. Preserve user drafts on recoverable errors within their authorized scope. Reconcile measured usage against the existing ledger.

## R9

**Collaboration and readiness, 19–20.** Enforce [handoff limits](INTEGRATIONS.md) and independently assess [release evidence](EVALUATION.md). Preserve partial outcomes. No automatic publication, release or implied specialist access.

## Skill catalogue

Each skill is proposed for the phase shown. The primary chat grant is `requirement_review`. Register other skills only as they become available. Search and analysis are read operations. Generation produces proposals. Persisting drafts, confirming links, approving, exporting and delegating require separate server-side action checks. A skill never confers its own approval.

| First phase | Skill IDs |
|---|---|
| [02 · Agent foundation](phases/02.md) | `requirement_review` |
| [03 · Requirement knowledge management](phases/03.md) | `requirement_search`, `requirement_summary` |
| [06 · Requirement extraction](phases/06.md) | `requirement_extract` |
| [07 · Requirement classification](phases/07.md) | `requirement_classify`, `requirement_normalize` |
| [08 · Requirement quality analysis](phases/08.md) | `ambiguity_detection`, `completeness_analysis`, `duplicate_detection`, `testability_analysis` |
| [09 · Requirement conflict detection](phases/09.md) | `consistency_check`, `conflict_detection`, `dependency_analysis`, `gap_analysis` |
| [10 · Requirement clarification](phases/10.md) | `requirement_clarification` |
| [11 · Requirement generation and baselines](phases/11.md) | `requirement_generate`, `srs_generate` |
| [12 · User stories and acceptance criteria](phases/12.md) | `user_story_generate`, `acceptance_criteria_generate` |
| [13 · Requirement traceability](phases/13.md) | `requirement_linking`, `traceability_analysis`, `coverage_analysis` |
| [14 · Change and impact analysis](phases/14.md) | `requirement_compare`, `change_impact_analysis`, `change_request_generate` |
| [15 · Test case generation](phases/15.md) | `test_scenario_generate`, `test_case_generate`, `test_coverage_analysis` |
| [16 · Implementation compliance](phases/16.md) | `implementation_compliance` |
| [18 · Monitoring and reporting](phases/18.md) | `requirement_report` |

For each skill define input and result schemas, required sources, limits, failure states, side effects, audit events and denial tests before enabling it. The linked phase defines its acceptance examples.
