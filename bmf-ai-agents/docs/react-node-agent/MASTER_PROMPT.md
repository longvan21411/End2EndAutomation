# React/Node.js Expert Agent short prompts

Use these prompts from the repository root. “React Node Agent”, “React/Node.js Agent” and “React/Express Agent” refer to this same roadmap. Keep the stored role `react_express`.

| Prompt | Action |
|---|---|
| `Implement React Node Agent Phase 01` | Implement and verify only the named phase, 01 through 17. |
| `Implement React Node Agent Phases 02–04` | Work through the inclusive range in order. Verify and record each phase before continuing. Stop at the first unresolved gate. |
| `Continue React Node Agent implementation` or `Resume React Node Agent implementation` | Check blockers and resume the first incomplete phase only. Report completion if all are verified. |
| `Show React Node Agent progress` | Summarize verified work, discrepancies, blockers and next phase. |
| `Review React Node Agent Phase 06` | Compare guide, source and tests. Report findings with paths. |
| `Verify React Node Agent Phase 06` | Run relevant checks and report evidence, failures and skips. |
| `Complete missing React Node Agent Phase 06 requirements` | Fix confirmed gaps, verify and update the register. |
| `Run React Node Agent regression tests` | Run the applicable suites and summarize results. |
| `Sync React Node Agent documentation` | Update Markdown only from verified behavior. Preserve open gaps. |

Questions, progress, review, verification and test requests leave tracked files unchanged. Keep this numbering distinct from AI, Agent Knowledge and Git Agent phases.

## Verification rules

1. Read the [register](IMPLEMENTATION_STATUS.md), requested [phase guide](IMPLEMENTATION_PLAN.md) and relevant [requirements](REQUIREMENTS.md) and [architecture](ARCHITECTURE.md). Inspect existing code and tests. Check predecessor evidence before dependent work. If a prerequisite is unverified, report the gap and avoid claiming downstream completion.
2. Reuse shared System Agent and Git services. Preserve role and skill identifiers, profile hashes, authorization, session history, checkpoint replay, integrations and existing token accounting. Keep executable logic in source control. Preserve unrelated changes. No implicit commit, push or deployment.
3. Add focused automated success, denial and failure tests. Include upgrade and historical-data checks for schema changes, scope changes and revocation for data access, idempotency and cleanup for jobs, and disposable targets for approval tests. Use isolated fixtures only in tests. Never use live credentials or production repositories for mutation tests.
4. Run focused checks first. For routing start with `.venv/bin/python -m unittest tests.test_ai_domains` where configured. Expand to affected [chat](../../../scripts/check-ai-chat.sh), [storage](../../../scripts/check-ai-storage.sh), [RAG](../../../scripts/check-ai-rag.sh) and [release](../../../scripts/check-ai-release.sh) checks. For UI changes run `npm run build` and relevant Playwright tests from [web](../../../web/package.json). Verify regressions for shared Git paths. Check documentation links and claims.
5. Fix in-scope failures and rerun. Record actual commands, results, skips, blockers and evidence in the register for implementation requests. Update affected Markdown. Mark Verified only if all required checks and phase acceptance criteria pass. Missing required services or skipped gates mean Blocked. Never substitute an earlier result for current evidence.
6. Report changes, verification, remaining issues and the next phase concisely. Summarize long outputs.
