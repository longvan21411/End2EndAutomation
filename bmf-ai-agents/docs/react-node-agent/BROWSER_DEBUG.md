# Reproduce a chat response in Playwright

Phase 09 registers `browser_debug` under `react_express`. Agent Management lists the skill. Running it requires an explicit API request, approved target and separate worker. The target list defaults to empty. Chat and static reviews never start containers. With no runner, use [static tracing](API_TRACING.md) and leave the reproduction unverified.

## Prepare a target

1. Apply [migration 029](../../../services/ai_agent/storage/migrations/029_agent_jobs.sql) through `.venv/bin/python -m services.ai_agent.migrate`. Follow [snapshot setup](PROJECT_PROFILES.md#setup). Grant the individual User Agent `browser_debug`, `api_contract_review`, `git_repository_tree` and `git_file_read`. The optional Express grant still controls server analysis.
2. Run the contract report. Choose a single same-origin POST trace with both Enter and click render paths in one permitted file. Use its repository UUID, SHA, file and numeric trace ID. External targets, dynamic paths, prefix rewrites, Flask service boundaries and separate repositories are outside this scenario.
3. On a dedicated Linux x86-64 Docker worker prepare a reviewed, self-contained app image built from the pinned revision. Independently verify provenance and inspect both images before approval. Use only a disposable guest identity with test data and an ephemeral in-memory service. Keep credentials, persistent volumes and production connections out of the images. Containers cannot reach the deployed Flask application or databases.
4. Install the locked web dependencies on the build host. Set CHROMIUM_PATH to an approved Playwright Linux `chrome-headless-shell` executable with its adjacent resources. Ensure Node 24, DejaVu Sans and the required shared libraries are installed. Run `bash scripts/build-browser-runner.sh`. This offline builder packages the local binaries, Playwright Core 1.66.1 and [reviewed runner](../../../services/ai_agent/runner/browser.cjs). Pin its printed local image ID and the app's local image ID. Neither image is pulled during execution.
5. Set AI_BROWSER_TARGETS to a JSON array in both API and worker configuration. Replace the placeholders below. Only an operator can approve these values. The app, client file, project, repository and revision must describe the same build. Keep one entry per project, repository and SHA.

```json
[
  {
    "project": "<authorized User Agent ID>",
    "repo": "<repository UUID>",
    "revision": "<40 lowercase hex digits>",
    "client": "<permitted relative path to the React source>",
    "app": "sha256:<64 lowercase hex digits>",
    "runner": "sha256:<64 lowercase hex digits>"
  }
]
```

## Application contract

The [chat-v1 manifest](../../../services/ai_agent/runner/chat.json) uses only http://127.0.0.1:4173 inside the app's isolated network namespace. The app must start promptly. Serve the page at GET / with an X-Source-Revision header equal to the approved commit. Bundle the client at GET /app.js. Only the selected POST endpoint may be invoked once per trigger. Avoid query strings, redirects, other resources, popups, service workers and sockets. The runner optionally reads /app.js.map from loopback with a bounded declared length. For source attribution, the mapped original name must match the approved client path exactly.

Expose data-testid values `composer`, `send`, `reply` and `error`. Each fresh context begins with an empty reply. The worker fills a fixed non-sensitive message, presses Enter or clicks Send, and checks for a successful response, a visible nonempty reply, a mounted composer and no visible error or page exception. It records only allowlisted event types, status, JSON indication, mapped line and DOM booleans. Screenshots and raw Playwright traces remain disabled. No response body, entered text, cookies, headers, exception text or console text belongs in the stored report.

## Submit and inspect

Send an authenticated POST to `/api/ai-agent/agents/{id}/react-node/browser_debug`. Use a fresh operation UUID per intended run. Retry the same submission with the same UUID to reuse its run during retention. Only the following fields are accepted. The ref may be omitted to use the configured branch.

```json
{
  "scenario": "chat-v1",
  "repo": "<repository UUID>",
  "ref": "main",
  "revision": "<40-character pinned SHA>",
  "trace_id": 0,
  "operation_id": "<operation UUID>"
}
```

HTTP 202 returns a run ID and scenario digest. Use the same endpoint with `/{run_id}` appended and POST one action.

| Body | Result |
|---|---|
| `{"action":"status"}` | Lifecycle, attempt, timestamps and cleanup flag |
| `{"action":"cancel"}` | Owner cancellation of queued or running work |
| `{"action":"artifact"}` | Authorized, digest-checked evidence for a completed browser execution |

Read each trigger's events alongside its Phase 08 source hops. The static spans identify candidates. The request and DOM events are browser observations. A missing map leaves a page error without a line. A failed assertion is a valid test result. A blocked or timed-out run never establishes correct behavior. Missing approval or revoked access returns 403. A moved head returns 409. Each new revision or permission change requires fresh evidence.

## Worker lifecycle

Schedule `.venv/bin/python -m services.ai_agent.run_browser` repeatedly on the dedicated worker, including while idle. Each invocation sweeps expired records and claims at most one job. Supply the same PostgreSQL, individual subject, User Agent, Git access and target configuration as the API. Keep Docker access out of Flask and both containers. Provision a dedicated restricted daemon. The worker host is trusted. Container isolation and the reviewed images are the execution boundary.

The [broker](../../../services/ai_agent/runner/broker.py) limits active work to two per owner and 32 total. Queue eligibility lasts five minutes with a single attempt and a 90-second lease. The browser pair has a 40-second execution budget. Each container runs as UID 65532 with dropped capabilities, read-only root, no host mounts, one CPU, 512 MiB memory, 96 processes and temporary storage. The app uses Docker network none. The browser shares only that network namespace. The worker polls cancellation and removes both containers. A subsequent sweep reclaims abandoned leases. Check cleanup_pending before considering resource cleanup complete.

PostgreSQL stores sanitized JSON for up to 24 hours of access. Physical deletion requires the recurring sweep. Stop new submissions by removing target approvals. Cancel active work and keep the sweeper running until cleanup completes. Rollback can leave the additive table intact without changing existing chat history.

## Verify locally

With approved local dependencies, Docker, node:24-slim and postgres:16-alpine available, run `bash scripts/check-browser-jobs.sh`. Supply BROWSER_TEST_IMAGE to reuse an approved local runner ID. [Automated fixtures](../../../tests/test_ai_browser.py) build a test-only React application in a temporary repository. The script uses disposable PostgreSQL and no production account. It prints the browser version, scenario digest and result for each case. See [recorded verification](IMPLEMENTATION_STATUS.md#phase-09-verification).
