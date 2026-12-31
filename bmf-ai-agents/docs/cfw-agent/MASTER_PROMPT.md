# CFW Expert Agent commands

Use the repository root and [CFW register](IMPLEMENTATION_STATUS.md). Resolve CFW Agent, CFW Expert Agent and CFW Project Agent here. Never infer another roadmap from a matching phase number.

| Request | Action |
|---|---|
| Show CFW Agent progress | Summarize evidence, discrepancies, blockers and next step. |
| Implement CFW Agent Phase 01 | Perform the audit. Write only audit evidence and status. |
| Implement CFW Agent Phases 02–05 | Process the inclusive range in order. Accept hyphen and en dash. |
| Continue CFW Agent implementation | Resume only the earliest incomplete phase. Resume is an alias. |
| Review CFW Agent Phase NN | Compare guide, code, permissions and tests. Report severity, location, reproduction and impact. |
| Verify CFW Agent Phase NN | Run applicable checks and report each acceptance criterion with pass, fail, skipped or missing evidence. |
| Complete missing CFW Agent Phase NN requirements | Correct confirmed gaps for that phase and verify. |
| Run CFW Agent regression tests | Use the [test matrix](TESTING.md) against isolated fixtures. |
| Review CFW Agent architecture | Compare service and data boundaries with the design. |
| Audit CFW Agent knowledge coverage | Report category coverage, stale entries and missing owners using authorized metadata only. |
| Assess CFW Agent production readiness | Compare evidence with the [release gates](EVALUATION.md). |
| Sync CFW Agent documentation | Update documentation only from verified evidence. |

Progress, questions, reviews, verification, knowledge audits, readiness and regression checks leave tracked files unchanged. Only explicit implementation or documentation requests update the register. A review request never starts implementation.

## Implementation procedure

1. Check local instructions, working changes and the [phase index](IMPLEMENTATION_PLAN.md). Reject invalid numbers. Read the named phase, its requirements and referenced contracts. Recheck prerequisite evidence on the current revision. Report missing prerequisites without expanding the request.
2. Identify existing behavior and the smallest gap. Preserve unrelated edits, session compatibility, grants and historical usage. Distinguish CFW design proposals from live APIs. Update only necessary files.
3. Start with focused tests. Exercise denial, stale state, replay and failure cases. Use disposable services. Check migrations on populated fixtures, UI on a built app and shared routes with the [regression matrix](TESTING.md).
4. Record revision, changed files, tests and outcomes, skips, rollback evidence, residual risks and next action. Verify each phase before advancing. Stop on the first unresolved required gate. A missing fixture or manual observation is not a pass. Reopen affected phases when evidence becomes invalid.
5. Report changes, verification and outstanding issues. Never infer authority for private uploads, live inference, external actions, shared database changes, commits, pushes or deployment from these commands.
