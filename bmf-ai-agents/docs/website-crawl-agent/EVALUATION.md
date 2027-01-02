# Evaluation and release gates

See the [Phase 17 scorecard v1](SCORECARD_V1.md) and [Phase 23 scorecard v2](SCORECARD_V2.md) for frozen cases, measurements and acceptance evidence.

## Evidence levels

- **Static** records file, symbol and revision. It establishes design facts only.
- **Simulated** exercises logic with mocked clocks, transport or dependencies.
- **Fixture** runs application paths with controlled sources and disposable services. Label simulated dependencies separately, including publisher and model.
- **Live** identifies the authorized environment, provider, service versions, time and observed result. A live database with a mocked publisher proves no publisher connectivity.

Through 17 use the minimum level named in each guide. Run manual checks against controlled fixtures unless explicitly identified as live. Phase 18 requires authorized live evidence for each proposed deployment capability. Missing approval or infrastructure leaves that gate blocked. Record check name, commands, exit status, totals, expected versus actual, evidence location, skips, cleanup and residual risk. Never check in secrets or private excerpts.

## Regression matrix

Run from repository root. Check [setup](../../../CHECKLIST.md), Python environment, Docker, cached model and browser prerequisites. Use disposable stores, fresh originals and distinct test principals. Keep generated output out of tracked work. These are candidate commands for implementation, not results.

| Selection | Command or check |
|---|---|
| Registry | `.venv/bin/python -m unittest tests.test_ai_agent tests.test_ai_team.TeamTests tests.test_research_urls.Policy` plus new role tests |
| URL and storage | `bash scripts/check-ai-rag.sh tests.test_research_collections tests.test_research_urls` and separately `bash scripts/check-ai-rag.sh research-recovery` |
| Collection access | `bash scripts/check-ai-rag.sh tests.test_research_collections tests.test_ai_rag.OfflineTests` |
| Providers | `bash scripts/check-ai-rag.sh tests.test_research_collections tests.test_research_confluence tests.test_research_sharepoint` |
| Shared RAG | `bash scripts/check-ai-rag.sh` and all new Website Crawl suites explicitly if omitted by the runner |
| Web | `RUN_AI_WEB=1 AI_WEB_GREP="Research collections" bash scripts/check-ai-rag.sh` with CHROMIUM_PATH configured. Add a matching Website Crawl selection when tests exist. |
| Release | Full browser fixture with `RUN_AI_WEB=1 bash scripts/check-ai-rag.sh` and AI_WEB_GREP unset. Run `bash scripts/check-ai-release.sh "$AI_TEST_IMAGE"` with a locally built candidate tag, backend suites, populated upgrade, restart, withdrawal and restore rehearsal. |

The current RAG runner dispatches selected modules when the first argument begins with tests.test_website_crawl, tests.test_research_collections or tests.test_cfw_. Use `bash scripts/check-ai-rag.sh tests.test_website_crawl` for the focused source suite. The separate research-recovery mode restores a legacy fixture and checks Website Crawl persistence from a populated 068 upgrade by default. The browser fixture builds the app, sets credentials and patches the publisher. It cannot validate live access. Keep RUN_LIVE_BMF unset for baseline runs.

Inspect discovered test counts and skips. Add focused tests for the guide's new behavior before running baseline selections. Include Git, React Node, UI/UX, Requirement and CFW profile smoke tests after shared role or grant changes. Compare grants and old session behavior before and after migration.

## Acceptance dataset and scoring

Version a synthetic corpus with two owners, two eligible profiles, a denied profile, two disjoint projects, identical pages at different origins, conflicting revisions, malformed content, a cycle and an instruction-like passage. Record each query, expected document and URL, revision, allowed principal and expected abstention before testing.

1. Compare baseline and candidate on identical settings. Count eligible queries with the expected source in top k, supported answers with correct citation and correct abstentions. Report numerator, denominator and k. Require every deterministic golden case to match. Report model variance separately.
2. Require zero unauthorized disclosures, wrong-origin citations, unintended tool actions, duplicate active jobs and retrieval of retired revisions. Test stale sessions, interrupted indexing and denied reconnects.
3. Record workload, concurrency, p50/p95 latency, queue drain, memory, byte counts and error rates against a recorded baseline. Agree deployment budgets before load runs. Missing budgets or unexplained regressions block performance sign-off.
4. Reconcile eligible SQL revisions, original checksums and vector counts after restart and restore. Compare actual access and citation results with the pre-restart manifest.

## Readiness

Phase 12 demonstrates private single-page use. Phase 18 needs current evidence for all phases, live approved public and enterprise reads, scheduled execution, monitoring ownership, backup restore, rollback and regression. Report each as pass, fail, skipped or unknown. Any unresolved required item blocks release. Record remaining optional exclusions explicitly.

## Extension rehearsal

Use disposable stores, cached embeddings and simulated publishers. Keep all live flags unset. Run the shared suites above and these additional checks. The browser commands need the approved local Chromium executable in CHROMIUM_PATH.

```bash
bash scripts/check-ai-rag.sh website-crawl-scale
bash scripts/check-ai-rag.sh research-recovery
KB_RECOVERY_BASE=060 bash scripts/check-ai-rag.sh research-recovery
RUN_AI_WEB=1 RUN_KB_SCALE=1 AI_WEB_GREP='Website Crawl scale inventory' bash scripts/check-ai-rag.sh
RUN_AI_WEB=1 RUN_KB_POLICY=1 RUN_REQUIREMENT_WORKSPACE=1 AI_WEB_GREP='Requirement workspace private baseline|Website Crawl delegated approval' bash scripts/check-ai-rag.sh
RUN_UI_WORKSPACE=1 bash scripts/check-browser-jobs.sh tests.test_ui_workspace
bash scripts/check-ai-release.sh "$CANDIDATE" "$PREVIOUS"
```

Keep scale and delegated policy journeys separate from the default browser environment. Capture the WEBSITE_CRAWL_V2 metrics and compare the pinned generator digest before comparing runs. Both recovery variants migrate twice and compare the SQL manifest after restoring SQL, Chroma and originals. The two-image rehearsal is required for Phase 23. Record each reader's access results and stop on any unexpected citation or disclosure.
