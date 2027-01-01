# CFW Expert Agent implementation plan

[Design](README.md) · [Commands](MASTER_PROMPT.md) · [Register](IMPLEMENTATION_STATUS.md)

Each guide owns one CFW phase. Implement in order. Every predecessor must remain verified. Numbers here do not refer to another agent's roadmap.

| Phase and guide | Outcome | Primary requirement |
|---|---|---|
| [01 · Baseline audit](phases/01.md) | Reproduce the CFW baseline before changing behavior. | R01 |
| [02 · Project identity and governance](phases/02.md) | Introduce opt-in, reusable project policy without changing built-in permissions. | R01 |
| [03 · Knowledge intake and retrieval](phases/03.md) | Supply CFW with trusted, searchable project facts. | R02 |
| [04 · Terminology and domain model](phases/04.md) | Resolve CFW abbreviations, aliases, units and ambiguous terms with provenance. | R02 |
| [05 · Architecture and components](phases/05.md) | Explain project components, responsibilities and design decisions. | R03 |
| [06 · Git repository and history](phases/06.md) | Resolve source and change history against an authorized immutable snapshot. | R04 |
| [07 · Requirements intelligence](phases/07.md) | Explain the difference between business intent, system obligations and approved software requirements. | R05 |
| [08 · Source navigation and explanation](phases/08.md) | Map software responsibilities to exact definitions, references and behavior. | R04 |
| [09 · API and interface intelligence](phases/09.md) | Explain documented and implemented interfaces and detect mismatches. | R06 |
| [10 · Frontend, backend and UI evidence](phases/10.md) | Connect user-visible behavior to components, server paths and authorized UI observations. | R06 |
| [11 · Build, deployment and CI/CD](phases/11.md) | Explain how a revision becomes an artifact and where it was observed. | R07 |
| [12 · Testing and verification intelligence](phases/12.md) | Explain test strategy, case design, execution and missing coverage for a build. | R07 |
| [13 · Incident investigation](phases/13.md) | Identify plausible causes using authorized runtime, change and test evidence. | R08 |
| [14 · Change impact and recommendations](phases/14.md) | Estimate affected components, interfaces, requirements and candidate tests before a change. | R08 |
| [15 · End-to-end traceability](phases/15.md) | Provide forward and reverse lifecycle links with reproducible coverage. | R09 |
| [16 · Project lessons and corrections](phases/16.md) | Turn reviewed corrections into reusable, scoped guidance with expiry. | R10 |
| [17 · Multi-agent orchestration](phases/17.md) | Coordinate authorized specialists for a single explicit project question. | R11 |
| [18 · Project dashboard](phases/18.md) | Give authorized users a single accessible entry to CFW work. | R12 |
| [19 · Monitoring and evaluation](phases/19.md) | Measure evidence quality, cost, activity, performance and regressions on a frozen candidate. | R13 |
| [20 · Production readiness and recovery](phases/20.md) | Make a release decision for an immutable CFW build and authorized scope. | R14 |

## Delivery decisions

- **01–05 · Project foundation.** Establish a trustworthy evidence-only answer before connecting any specialist. Use approved documentation for the initial component map.
- **06–10 · Specialist reads.** Verify each adapter independently. Resolve one end-to-end interface with a requirement pin, source pin and separate observation.
- **11–16 · Lifecycle evidence.** Introduce release and test observations before measuring impact. Use confirmed edges for coverage and independent approval for lessons.
- **17–19 · Coordination and usability.** Add explicit orchestration after individual reads can be replayed safely. Deliver a combined workspace and compare quality against the frozen baseline.
- **20 · Release decision.** Require current evidence for each shipped capability. Scope reductions require a recorded decision. Missing integration evidence never constitutes a pass.

Build and test UI slices alongside their services. Phase 18 consolidates them. Capture evaluation fixtures and baseline timings from 01 onward. Freeze the independent holdout before tuning. See [testing](TESTING.md) and [evaluation](EVALUATION.md).
