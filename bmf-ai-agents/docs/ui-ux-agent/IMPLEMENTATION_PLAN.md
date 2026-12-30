# UI/UX Expert Agent implementation plan

This independent roadmap covers [requirements](REQUIREMENTS.md) R1–R8. Use the [short prompts](MASTER_PROMPT.md) and [register](IMPLEMENTATION_STATUS.md) to distinguish verified, blocked and planned work.

| Guide | Deliverable | Requirement |
|---|---|---|
| [01 · Existing infrastructure audit](phases/01.md) | Map dependencies and prove the baseline | R1 |
| [02 · Agent foundation](phases/02.md) | Register an internal design reviewer | R1 |
| [03 · Design knowledge management](phases/03.md) | Retrieve approved guidance with citations | R2 |
| [04 · Project design profile](phases/04.md) | Pin project conventions to source evidence | R2 |
| [05 · Design system analysis](phases/05.md) | Build a traceable token and component inventory | R3 |
| [06 · Browser inspection](phases/06.md) | Collect bounded DOM and computed-style evidence | R3 |
| [07 · Screenshot intelligence](phases/07.md) | Link visual claims to protected image regions | R3 |
| [08 · Accessibility evaluation](phases/08.md) | Combine automated checks with manual review | R4 |
| [09 · Responsive design](phases/09.md) | Verify layouts across controlled environments | R4 |
| [10 · UX workflow analysis](phases/10.md) | Trace user goals and task friction | R5 |
| [11 · Visual regression](phases/11.md) | Compare compatible approved captures | R6 |
| [12 · Design generation](phases/12.md) | Produce reviewable alternatives and developer handoff | R6 |
| [13 · Project design memory](phases/13.md) | Retain reviewed design decisions | R2 |
| [14 · Management dashboard](phases/14.md) | Expose the complete scoped workspace | R7 |
| [15 · Monitoring and reporting](phases/15.md) | Reconcile activity, evidence, usage and health | R7 |
| [16 · Multi-agent implementation](phases/16.md) | Delegate a reviewed design under explicit authorization | R8 |
| [17 · Evaluation and production readiness](phases/17.md) | Decide release from independently verified evidence | R8 |

## Sequencing

Verify each predecessor before advancing. The approved automated sequence for Phases 09–15 defers only Phase 07 live vision verification and Phase 08 manual screen-reader verification. Track both outstanding checks in the [register](IMPLEMENTATION_STATUS.md). The first four phases establish access and provenance. Phases 05–11 add independent evidence types. Phases 12–13 turn evidence into reviewed specifications and memory. Phases 14–15 expose real results and monitoring. Phases 16–17 require controlled integration and independent release evidence.

Each phase owns its necessary API, permissions, migration, tests, observability and operating notes. Do not defer backend controls to the dashboard phase. Follow the [shared contracts](ARCHITECTURE.md#shared-service-contracts) and extend existing services only when required by a verified gap.
