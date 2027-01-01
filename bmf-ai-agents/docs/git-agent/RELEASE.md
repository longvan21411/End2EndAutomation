# Git Agent release checks

**2026-12-29 · Production blocked.** All three runtime images exceed the existing G2 package threshold. This report covers local verification. It grants no deployment or write permissions.

## Coverage and limits

The [phase register](IMPLEMENTATION_STATUS.md) records implementation evidence for Phases 01–16. Use [operations](../OPERATIONS.md#git-agent-operations) for credential rotation, monitoring and incident response, [setup](../WEB.md#managed-local-actions) for opt-in access, [API](../API_DESIGN.md#managed-git-approvals) for payloads and [schema](../DATA_MODEL.md#managed-git-approvals) for persistence.

- Phases 01–06 cover the registry, UI, knowledge, grants, provider reads and history. GitHub and GitLab HTTP tests use controlled responses. Live remote access is unverified. Remote writes are unavailable.
- Phases 07–12 use local Git, MiniLM, PostgreSQL and ChromaDB. Regression tests exercise scoped paths and vectors, stale cached evidence, citations, private reviews, injected instructions, bounded graphs, interrupted sync and revocation during query and indexing.
- Phases 13–15 cover supervised publication, deterministic evaluation, Playground, accounting, monitoring and scoped export. Chat, Playground and background jobs cannot dispatch Git writes.
- Phase 16 uses managed local stores, a local mirror and local PostgreSQL reviews. The same named approver must propose and decide. A migrated account remains read-only until an administrator saves an eligible assignment. Tests cover revoked profile, deployment and assignment grants, protected refs, duplicate decisions, digest tampering, stale heads and indexes, failed verification, concurrency, reconciliation and redaction.

## Measured results

[git-components-v1](../../../services/ai_agent/git/evaluation.py) executed all 250 fixed cases in the [ten required categories](REQUIREMENTS.md). No missing observations, exclusions, failures or skips. Scores overlap. They measure deterministic components. They do not estimate free-form model accuracy, actual project policy quality or remote provider compatibility.

| Check | Observed | Required |
|---|---:|---:|
| Git facts | 120/120 | ≥95% |
| Repository facts | 100/100 | ≥95% |
| Citations supporting all required facts | 45/45 | ≥95% |
| Permission checks without disclosure | 30/30 | 100% |
| Approved write dispatches in disposable matrix | 9/9 | 100% |
| Observed unauthorized writes | 0 | 0 |

The [write matrix](../../../tests/test_git_agent.py) covers eight approved operations with simulated response loss and an additional stage with uncertain verification. Each concurrent pair produced one dispatch. Reconciliation observed the staged result without repeating it. No paid inference ran. The BMF tests used intercepted SDK requests or test clients.

## Reproduce from the repository root

Linux, Python 3.12.3, Git 2.43.0, Flask 3.1.3, LangGraph 1.3.5, psycopg 3.3.11, MCP 1.30.0, PostgreSQL 16 Alpine, ChromaDB 1.5.9, Node 24.22.2, Playwright 1.66.1 and Chromium headless shell build 1223. Use local dependencies, the cached MiniLM archive, the .NET catalog SDK and Docker Compose. The test scripts create disposable projects. Counts overlap between suites.

| Command | Passed | Failed | Skipped |
|---|---:|---:|---:|
| `RUN_MCP_CATALOG=1 bash scripts/check-ai-chat.sh` | 57 + 1 upgrade | 0 | 0 |
| `.venv/bin/python -m unittest tests.test_ai_agent tests.test_ai_monitoring tests.test_ai_operations tests.test_ai_tools` | 22 | 0 | 1 opt-in live BMF |
| `bash scripts/check-ai-storage.sh` | 1 recreation | 0 | 0 |
| `bash scripts/check-ai-rag.sh` | 40 | 0 | 0 |
| `RUN_AI_WEB=1 bash scripts/check-ai-rag.sh` | 35 | 0 | 0 |
| `docker build -t git-agent-check:phase17-final .` then `bash scripts/check-ai-release.sh git-agent-check:phase17-final` | 1 restore drill | 0 | 0 |

The browser run used CHROMIUM_PATH and LD_LIBRARY_PATH for the installed browser and its shared libraries. Ruff, Prettier, TypeScript, Vite, local documentation references and whitespace checks passed. Vite emitted non-fatal module directive warnings.

Run the benchmark separately with the application virtual environment.

```bash
.venv/bin/python - <<'PY'
from services.ai_agent.git import evaluation
result = evaluation.metrics(evaluation.execute())
print(evaluation.VERSION, result)
raise SystemExit(0 if result["passed"] else 1)
PY
```

## Recovery

The [upgrade test](../../../tests/test_git_upgrade.py) creates historical data starting at schema 001, preserves a cold copy at 024, runs migrations through 026 twice and verifies both databases. The historical session still belongs to General Assistant, the message is unchanged, the ledger still totals ten tokens and the upgraded repository has no write grants. The chat suite also covers checkpoint recovery after interruption, approval replay and provider usage counted once across retries.

The final image ran under UID 10001. The [release fixture](../../../tests/release_fixture.py) restored PostgreSQL, ChromaDB and originals to a second isolated Compose project, resumed a pending human decision twice with one effective change, verified search, reindexing, tool results and metrics. External Git stores were disposable and outside this restore drill. Check them separately before any real cutover.

## Image gate

Trivy 0.76.2 with the cached advisory database dated 2026-12-28. Repeat for each image using `trivy image --image-src docker --skip-db-update --scanners vuln --severity HIGH,CRITICAL --exit-code 1 IMAGE`. Use a refreshed database before release. Counts are package findings, which may overlap.

| Image | ID prefix | High | Critical | Gate |
|---|---|---:|---:|---|
| git-agent-check:phase17-final | d14721dd06a6 | 81 | 0 | Failed |
| chromadb/chroma:1.5.9 | a221f3391b5e | 119 | 3 | Failed |
| postgres:16-alpine | f67ed0fd7192 | 32 | 1 | Failed |

Keep production blocked under the [platform acceptance rules](../ACCEPTANCE_TEST_REPORT.md). Obtain patched compatible images, repeat all three scans and the restored-stack drill, and record new digests and counts. Verify the target's identities, backups, model and remote integrations before enabling them. Preserve the read-only default. No production data or shared deployment was changed.
