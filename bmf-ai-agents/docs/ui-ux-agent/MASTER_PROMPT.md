# UI/UX Expert Agent short prompts

Use from the repository root. “UI/UX Agent”, “UI UX Agent” and “UI/UX Expert Agent” use this roadmap only. The registered role ID is `ui_ux`.

| Prompt | Action |
|---|---|
| `Implement UI/UX Agent Phase 01` | Complete only the named guide, 01 through 17. Phase 01 is an audit. |
| `Implement UI/UX Agent Phases 02–04` | Work in order, inclusive. Accept a hyphen or en dash. Verify and record each phase before advancing. Stop at the first unresolved gate. |
| `Continue UI/UX Agent implementation` or `Resume UI/UX Agent implementation` | Recheck blockers and resume the first incomplete phase only. Report completion if all are verified. |
| `Show UI/UX Agent progress` | Summarize the register, discrepancies, blockers and next phase. |
| `Review UI/UX Agent Phase 08` | Compare guide, implementation and tests. Report gaps with paths. |
| `Verify UI/UX Agent Phase 08` | Run relevant checks and summarize evidence, failures and skips. |
| `Complete missing UI/UX Agent Phase 08 requirements` | Fix confirmed gaps, retest and update the register. |
| `Run UI/UX Agent regression tests` | Run applicable suites and report results. |
| `Sync UI/UX Agent documentation` | Update Markdown only from verified behavior. |

Questions, progress, review, verification and test requests leave tracked files unchanged. Keep AI, Agent Knowledge, Git and React Node phase numbers separate.

## Verification rules

1. Read the [register](IMPLEMENTATION_STATUS.md), requested [guide](IMPLEMENTATION_PLAN.md), relevant [requirements](REQUIREMENTS.md) and [architecture](ARCHITECTURE.md). Check current source, tests and predecessor evidence. Report missing prerequisites before starting dependent work.
2. Preserve unrelated changes, historical data, grants, integrations, trace IDs and original usage accounting. Keep executable logic under source control. Use isolated test fixtures and disposable targets. No implicit live inference, private uploads, shared migrations, commit, push or deployment.
3. Add focused success, denial, failure and regression tests for changed behavior. Include revocation, cross-project access, replay, timeouts, cleanup and populated upgrade/rollback checks as applicable. Phase 01 runs baseline checks without application changes.
4. Start routing checks with `.venv/bin/python -m unittest tests.test_ai_domains` where configured. Expand to affected [Chat](../../../scripts/check-ai-chat.sh), [storage](../../../scripts/check-ai-storage.sh), [RAG](../../../scripts/check-ai-rag.sh), [browser](../../../scripts/check-browser-jobs.sh) and [release](../../../scripts/check-ai-release.sh) suites. Review prerequisites before running scripts. For UI changes run `npm run build` and relevant Playwright tests from [web](../../../web/package.json). Include manual checks where required.
5. Fix in-scope failures and rerun. For implementation requests update the register and affected Markdown, check links and report changes, commands, outcomes, blockers and next action. Mark Verified only with evidence for all exit criteria. Missing services, unsupported capabilities and skipped required checks are Blocked. Never reuse earlier test results as current verification.
