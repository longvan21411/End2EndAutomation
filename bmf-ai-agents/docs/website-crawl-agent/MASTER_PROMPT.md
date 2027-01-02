# Website Crawl Agent commands

Start at the repository root. Read [routing](../../../AGENTS.md), the [register](IMPLEMENTATION_STATUS.md), [plan](IMPLEMENTATION_PLAN.md) and relevant guides. Keep this roadmap independent of Research and all other phase numbers.

| Request | Action |
|---|---|
| Implement Website Crawl Agent Phase NN | Work on exactly one phase. For 01 write only audit evidence and register updates. |
| Implement Website Crawl Agent Phases NN–NN | Accept hyphen or en dash. Process both endpoints and all intervening phases in order. |
| Continue Website Crawl Agent implementation | Resume the earliest unverified phase only. If all are verified report readiness. |
| Show Website Crawl Agent progress | Count statuses, identify missing or stale evidence, blockers and next phase. |
| Review Website Crawl Agent Phase NN | Compare guide, implementation and tests. Report findings by severity with file, location, impact and reproduction. |
| Verify Website Crawl Agent Phase NN | Run applicable checks and report pass, fail, skip or missing evidence per criterion. |
| Fix Website Crawl Agent Phase NN | Reproduce confirmed gaps, correct within scope, verify again and update evidence. Keep 01 audit-only. |
| Run Website Crawl Agent regression | Run the [regression matrix](EVALUATION.md) for implemented features. Identify unimplemented coverage separately. |
| Show Website Crawl Agent readiness | Report each release gate, deployment dependencies, unresolved risks and release recommendation. |

Questions, progress, review, verification, regression and readiness leave tracked files unchanged. Use isolated workspaces for generated outputs. Do not initiate private imports, live calls, shared migrations, deployments, commits or pushes without authorization.

## Execution procedure

1. Check working changes. Require phases 01–23 and reject reversed ranges. Check every earlier phase against the current revision and affected contracts. Report missing prerequisites without expanding scope.
2. Read the guide and linked contracts. Identify the smallest gap against current behavior. Preserve unrelated work, existing profiles, approvals and data. Keep unfinished capabilities disabled.
3. Test focused changes first, then shared paths. Run the guide's manual check. Use the evidence levels and gates in [evaluation](EVALUATION.md).
4. An explicit documentation correction request may update the requested guides and audit without advancing phase status. For implementation or fixes, record the result even when blocked. Reopen dependent evidence invalidated by changes. Stop at the first unresolved required gate. Never count a skip as a pass or infer live success from a fixture.
5. Before advancing, verify each criterion and record evidence in the register. Report changes, checks, skips, remaining risks and next eligible phase.

## Documentation crawling

Use the [ordered guides](IMPLEMENTATION_PLAN.md#ordered-guides) for commands such as `Implement Website Crawl Agent Phase 19`, `Implement Website Crawl Agent Phases 19–22` and `Verify Website Crawl Agent Phase 23`. Check the Phase 18 live evidence and operations acceptance first. A closed checklist does not supply these results. While blocked, report missing evidence and stop before implementation.

Use synthetic Backstage-style and unrelated documentation fixtures. Require independent authorization for live publisher reads, including metadata discovery. Phase 23 repeats release qualification for the extended build. Report the two release decisions separately.
