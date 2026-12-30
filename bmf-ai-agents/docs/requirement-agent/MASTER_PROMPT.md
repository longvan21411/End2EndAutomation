# Requirement Expert Agent master prompts

Use from the repository root. “Requirement Agent”, “Requirements Agent” and “Requirement Expert Agent” refer to this [independent plan](IMPLEMENTATION_PLAN.md). Use two-digit phases 01–20.

| Prompt | Action |
|---|---|
| Implement Requirement Agent Phase 01 | Complete the named guide only. Phase 01 is an audit. |
| Implement Requirement Agent Phases 02–05 | Process the inclusive range in order. Accept a hyphen or en dash. Stop at the first unresolved gate. |
| Continue Requirement Agent implementation | Recheck the earliest incomplete phase and resume only that phase. Accept Resume as an alias. Report completion if all are verified. |
| Show Requirement Agent progress | Summarize the register, discrepancies, blockers and next action. |
| Review Requirement Agent Phase 08 | Compare the guide, source and tests. Report findings by severity with paths. |
| Verify Requirement Agent Phase 08 | Run applicable checks and report evidence against each exit criterion. |
| Complete missing Requirement Agent Phase 08 requirements | Fix confirmed gaps in the named phase, verify and record the result. |
| Run Requirement Agent regression tests | Run the applicable regression matrix and report failures and skips. |
| Sync Requirement Agent documentation | Update Markdown from verified behavior only. |

Questions, progress, review, verification and regression requests leave tracked files unchanged. A missing prerequisite does not authorize implementation of an earlier phase. Report invalid ranges and unmet prerequisites.

## Implementation procedure

1. Read the [register](IMPLEMENTATION_STATUS.md), linked phase, relevant [requirements](REQUIREMENTS.md), [architecture](ARCHITECTURE.md) and referenced design sections. Check local instructions and unrelated edits.
2. Compare source and tests with the proposed design. Verify predecessor evidence, permissions and available services. Identify exact gaps and the smallest change that satisfies the phase.
3. Complete the phase, preserving existing data, grants, sessions, trace IDs and original usage accounting. Use synthetic inputs and isolated disposable targets. Do not infer authorization for private uploads, live inference, shared migrations, external writes, commits, pushes or deployment.
4. Apply the verification rules, fix in-scope failures and rerun. Update affected guides and the register before advancing. Summarize changes, checks, unresolved issues and next action.

## Verification rules

- Start with focused success, failure, denial and replay tests. Include cross-account and cross-project isolation, revocation, stale versions, cancellation and cleanup where relevant. Verify populated upgrades and rollback for schema changes.
- Inspect prerequisites before running scripts. Use `.venv/bin/python -m unittest tests.test_ai_domains` for routing. Expand to [chat](../../../scripts/check-ai-chat.sh), [storage](../../../scripts/check-ai-storage.sh), [retrieval](../../../scripts/check-ai-rag.sh), [browser jobs](../../../scripts/check-browser-jobs.sh) and [release](../../../scripts/check-ai-release.sh) as affected. From [web](../../../web/package.json) run `npm run build` and relevant Playwright tests for UI changes.
- Apply the [evaluation matrix](EVALUATION.md). Validate new links and keep evidence free of private content. Never reuse historical runs as current verification. A required check that fails, is skipped or cannot run blocks verification. Distinguish optional integrations from required checks before testing.
