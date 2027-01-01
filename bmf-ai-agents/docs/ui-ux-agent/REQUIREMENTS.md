# UI/UX Expert Agent requirements

**Target scope.** [Status](IMPLEMENTATION_STATUS.md) separates available services from work in this [plan](IMPLEMENTATION_PLAN.md). The product goal is to let an authorized project assistant explain an interface issue, show the evidence, preview an improvement and verify an approved change.

## User journeys

- A CFW user asks why chat appears blank. Distinguish a source hypothesis from a reproduced symptom. Offer an explicit audit of an approved disposable build. Compare Enter and Send, pending, empty response, error, retry and restored state. Cite the affected region and trace. Never infer database success from a rendered bubble.
- A designer compares a change with the last approved mobile baseline, reviews masked differences alongside the design rules, annotates exceptions and requests a revised preview. An exception has an owner, rationale, scope and expiry.
- A maintainer approves a specific specification for engineering review. Show unsupported edits, failed tests and unresolved issues. A reviewer compares the resulting build with the approved design. A design decision alone grants no repository access.
- A FLeaT user cannot discover CFW findings, documents, media, counts or suggestions through any of these paths.

## Functional scope

| ID | Required behavior | Phases |
|---|---|---|
| R1 | Inventory shared services and register internal role `ui_ux`. Configuration grants individual skills to User Agents. Preserve historical selections, role IDs and checkpoints. | 01–02 |
| R2 | Retrieve cited, licensed guidance and authorized project rules. Pin repository, revision, theme, component library and approved decisions. Report conflicts and uncertainty. | 03–04, 13 |
| R3 | Inspect semantic tokens, typography, hierarchy, density, spacing, alignment, colors, icons, component variants, interaction states and light/dark themes. Separate source values from observed styles. | 05–07 |
| R4 | Evaluate WCAG 2.2 A/AA checks, keyboard use, assistive technology tasks, zoom, reflow, touch and orientation. State manual coverage and remaining barriers. | 08–09 |
| R5 | Model personas, user stories, information architecture, navigation, forms, onboarding, feedback, recovery and task friction. Distinguish predicted issues from consented observations. | 10 |
| R6 | Compare approved captures, explain changes, generate alternatives and a usable, accessible design specification. Make human review explicit. | 11–12 |
| R7 | Provide scoped management, reports, trace links, exports, deletion and audit history. Display actual data only. | 14–15 |
| R8 | Delegate approved engineering work through existing agents, recheck outcomes, evaluate quality and gate deployment. | 16–17 |

## Skill catalogue

Use the [register](IMPLEMENTATION_STATUS.md) to check availability across 24 planned skills. See the [evaluation and proposal guide](EVALUATION.md) for the bounded browser scenarios, visual comparisons and design handoff. Use the [phase index](IMPLEMENTATION_PLAN.md) for ownership. Keep one source-controlled manifest with purpose, input/output schema version, permission requirements, dependencies, limits, execution mode, audit policy and enabled state. Deny missing dependencies. Assignment of a review skill never implies access to a repository, worker, artifact, model, other project or write operation.

| Phase | Skills |
|---|---|
| 02 | `ui_review` |
| 03 | `ui_knowledge_search` |
| 05 | `ui_design_system`, `ui_design_tokens`, `ui_layout_analysis`, `ui_color_analysis`, `ui_typography_analysis`, `ui_component_analysis` |
| 07 | `ui_screenshot_analysis` |
| 08 | `ui_accessibility_audit` |
| 09 | `ui_responsive_analysis` |
| 10 | `ux_review`, `ux_user_journey`, `ux_navigation_analysis`, `ux_form_analysis`, `ux_feedback_analysis`, `ux_persona_analysis`, `ux_usability_test` |
| 11 | `ui_visual_regression` |
| 12 | `ui_wireframe`, `ui_mockup`, `ui_prototype`, `ui_design_handoff` |
| 16 | `ui_implementation_review` |

## Findings and decisions

Each finding includes stable rule and version, affected page/component and state, environment, actual and expected behavior, evidence reference, reproduction steps, severity, confidence, user impact, recommendation, effort estimate and retest. Label observations, heuristic judgments and unknowns separately. Deduplicate the same rule, state and component while retaining viewport evidence.

Prioritize blocked essential tasks without recovery as critical, major barriers as high, recoverable friction as medium and polish as low. Show impact before effort. Keep accepted risk visible. Resolve only after a linked passing retest. An AI suggestion cannot approve its own change.

## Management workspace

Agent Management → System Agents → UI/UX Agent is the entry point. Keep Chat selection limited to authorized User Agents. Provide these navigable views with accessible names and stable scoped deep links.

| Views | User actions and real data |
|---|---|
| Overview, Skills, Settings | Select project and approved build, inspect dependencies, grants, worker availability, versions and limits. Start or cancel an authorized audit. |
| Knowledge, Projects, Design System | Inspect citations, freshness, revision, component inventory, token aliases, conflicts, approved exceptions and change history. |
| Browser Inspection, Screenshots | Inspect steps, redacted artifacts and capture conditions. Explain unavailable or expired evidence. |
| UI Audits, UX Analysis, Accessibility, Responsive Design | Filter by severity, page, state, viewport and status. Inspect evidence and manual tasks. Assign review and record disposition. |
| Visual Regression, Design Studio | Compare side by side or with overlays and text summaries. Review baseline changes separately from design proposals. |
| Recommendations, Implementation History | Inspect specifications, diff scope, approvals, test results and remaining work. Export an authorized report. |
| Evaluations | Inspect suite version, denominators, uncertainty, regressions and gate decisions. |

Show trends only across compatible rubric versions and coverage. For each dimension report passed applicable checks divided by evaluated applicable checks, plus evaluated/eligible coverage, missing checks and critical blockers. Suppress scores for incomplete required checks, empty denominators or missing rubric. Keep subjective ratings separate. Never infer conformance from a score.

All views handle loading, empty, partial, stale, forbidden, canceled, failed and offline states without losing navigation. Preserve permitted filters after refresh, clear old project state immediately on switching or revocation, ignore late responses and avoid secrets in URLs or storage. Require keyboard access, visible focus, text alternatives, announced status, reduced motion and responsive layouts.

## Nonfunctional acceptance

Enforce the [architecture boundaries](ARCHITECTURE.md) on every path. Keep disabled features inert. Limit time, concurrency, artifact size, retention and cost. No production fixtures, duplicate usage accounting, automatic training, arbitrary browser destinations or automatic repository writes. Require focused positive, denial and failure checks per guide and the independent [release gates](phases/17.md).
