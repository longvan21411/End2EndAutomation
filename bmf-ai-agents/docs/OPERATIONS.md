# AI operations and release checklist

Start with the [acceptance report](ACCEPTANCE_TEST_REPORT.md). A passing functional test does not authorize deployment. Resolve image findings and review the environment-specific controls below before shared use.

## Provision and upgrade

1. Follow [storage](STORAGE.md), [individual identities](CHAT.md), [model setup](BMF.md) and [web startup](WEB.md). Store secrets in a managed secret provider for shared environments. Use HTTPS at the ingress. Limit /metrics and platform diagnostics to trusted operators. Keep PostgreSQL, Chroma and the sample catalog on private networks. The Compose ports bind to loopback. Chroma has no application-level authentication in this stack.
2. Build the [root image](../../Dockerfile) with Docker BuildKit. The Node stage compiles the React app. Python installs the pinned runtime dependencies without Ruff or Jupyter. The runner uses UID 10001. The [Compose API](../../compose.yaml) drops capabilities, disallows privilege escalation, and mounts separate originals and model caches. PostgreSQL and Chroma use separate data volumes. The optional catalog uses the .NET image's unprivileged application user.
3. Before upgrades, stop writers and take the backup below. Use the original image versions for the restore rehearsal. Run `.venv/bin/python -m services.ai_agent.migrate` against the target PostgreSQL database before starting host workers. The command serializes migrations and sets up LangGraph checkpoints. Compose runs it automatically. Use a dedicated migration role with DDL permission and separate least-privilege runtime access in shared environments. The local Compose database bootstrap user has elevated privileges.
4. Start the local stack with `docker compose --profile ai up -d --build --wait`. Include `--profile mcp` to start the optional catalog. Review `docker compose --profile ai ps`, then run `REQUIRE_AI_WEB=1 scripts/smoke-test.sh http://127.0.0.1:5000`. Check a representative search, a probe question and the workflow history with a test identity. The smoke script exercises the existing platform and anonymous access boundaries. Use the isolated acceptance drill for writes and recovery.
5. G1 runs the existing code, unit and compliance checks plus [AI acceptance](../../.github/actions/verify-ai/action.yml), browser tests and the local .NET integration. G2 builds and exercises the image before scanning the API, optional catalog and storage images, and transfers the compiled web artifact to the existing Gunicorn deployment job. The runner deployment is a smoke environment. A shared rollout still requires provisioned storage, identity, migration, release artifacts and an explicit target. Never rely on a PID backup as a data rollback.

## Backup and recovery

Back up PostgreSQL, the entire Chroma volume and originals as a single set. Pause API traffic and all writers including indexing CLI processes. Keep the migration version, image digests, configuration and model checksum with each backup. Use encrypted, access-controlled storage outside the repository and retain keys separately. The MiniLM cache can be regenerated. Host deployments must include AI_ORIGINALS_DIR.

For the Compose API, run in Bash from the project root. Use the actual project name and environment. Record the resulting backup location and verify all three archives before restarting. If a step fails, keep the partial backup separate and restore normal service from the unchanged volumes.

```bash
set -euo pipefail
umask 077
backup=$(mktemp -d "$HOME/bmf-backup.XXXXXXXX")
echo "$backup"
stack() { docker compose --profile ai "$@"; }
stack stop api chromadb
stack exec -T postgres sh -ec 'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > "$backup/postgres.dump"
docker run --rm --volumes-from "$(stack ps -aq chromadb):ro" --entrypoint tar postgres:16-alpine -C /data -cf - . > "$backup/chroma.tar"
docker run --rm --volumes-from "$(stack ps -aq api):ro" --entrypoint tar postgres:16-alpine -C /app/.ai-originals -cf - . > "$backup/originals.tar"
(cd "$backup" && sha256sum postgres.dump chroma.tar originals.tar > SHA256SUMS)
stack up -d --wait
```

Restore trusted backups into a **fresh** project with the matching release checked out. Keep the original project and archives intact. Do not overwrite an existing cluster. The [automated release drill](../../scripts/check-ai-release.sh) performs this procedure with disposable data.

```bash
(cd "$backup" && sha256sum -c SHA256SUMS)
restore_project="bmf-restore-$(date +%s)-$$"
restore_stack() {
    POSTGRES_PORT=0 CHROMA_PORT=0 PORT=0 docker compose --profile ai -p "$restore_project" "$@"
}
restore_stack build api
restore_stack up -d --wait postgres
restore_stack exec -T postgres sh -ec 'pg_restore --exit-on-error --no-owner -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < "$backup/postgres.dump"
restore_stack create --no-build chromadb api
docker run --rm -i --volumes-from "$(restore_stack ps -aq chromadb)" --entrypoint tar postgres:16-alpine -C /data -xf - < "$backup/chroma.tar"
docker run --rm -i --volumes-from "$(restore_stack ps -aq api)" --entrypoint tar postgres:16-alpine -C /app/.ai-originals -xf - < "$backup/originals.tar"
restore_stack up -d --wait
restore_stack port api 5000
```

Compare ownership, document revision counts and representative search citations. Reindex a disposable file to verify original access. Inspect pending actions without approving real changes. Reapply any deletions since the backup before authorizing traffic. When rolling back an incompatible migration, restore the matching database and volumes with the previous image and reconcile intervening writes before switching back. No automatic down migration is provided.

## Monitoring

Scrape /metrics from a trusted network. [Gunicorn configuration](../../gunicorn.conf.py) creates one private temporary directory per master before workers import Flask. Use the repository root as the working directory and avoid preload. If setting PROMETHEUS_MULTIPROC_DIR externally, provide an empty directory per master and manage its lifetime. Do not share it between replicas. Standalone Flask exposes process-local metrics. Counters reset at master replacement.

| Series | Interpretation |
| --- | --- |
| http_requests_total, http_request_duration_seconds | Filter endpoint by ai_agent.* for request rate, HTTP errors and latency. Unmatched paths share one label. |
| ai_tokens_total | Provider-reported input and output totals from successful inferences. Missing usage is unknown. |
| ai_dependency_checks_total | Observed BMF inference, database connection, Chroma request and MCP discovery outcomes. Silence is unknown. |
| ai_retrieval_total | Document and memory queries by hit, empty or error. |
| ai_tool_calls_total | Registry attempts and probe checks by allowlisted tool and outcome. Unrecognized names become unknown. |
| ai_workflows_total, ai_approvals_total | Workflow transitions and accepted approve or reject decisions. Idempotent replays skip decision counting. |
| ai_step_duration_seconds | Role and outcome latency for workflow nodes. See owner-scoped workflow history for individual events. |

Watch for rising 429 and 5xx rates, dependency errors, repeated empty searches and interrupted workflows. For example, use `sum by (component) (rate(ai_dependency_checks_total{outcome="error"}[5m]))`. /healthz, /livez and /readyz describe the Flask worker. They do not establish BMF, storage or catalog availability.

## Security review and troubleshooting

- **Access** — Individual tokens identify owners. Shared tokens cannot read sessions or documents. Set explicit [tool grants](TOOLS.md), repository readers and [approvers](WORKFLOWS.md). Review retention, token rotation, production identity integration and external model data handling before opening access. Keep the worker behind an authenticated gateway.
- **Limits** — AI_REQUESTS_PER_MINUTE defaults to 120 combined authenticated writes, monitoring requests and MCP discovery calls per identity per worker in a sliding minute. A 429 includes Retry-After. Apply cluster-wide quotas, connection limits and unauthenticated throttling at ingress. Allow multipart overhead above the 20 MiB file limit. Other AI request bodies are capped at 128 KiB. Enforce CPU, memory, parser isolation and malware screening appropriate to the upload population.
- **Untrusted input** — [Uploads](RAG.md) use generated paths, extension, content, page and chunk checks. RAG excerpts cannot enable tools. The probe reviewer checks exact excerpts. Ordinary model citations establish a source reference and cannot guarantee factual accuracy. The browser disables raw HTML and remote images. Keep sensitive material out of public item data.
- **Redaction and retention** — Access logs use route templates, AI responses disable caching and AI request IDs are server-generated. Do not enable SDK debug logs in production. Review ingress logs separately. Sessions and workflow history persist until deletion. Deleting a document hides citations but historical quotes may remain. Memory is opt-in. Set a deletion schedule for sessions, originals, vectors, logs and backups before shared use. See [deletion behavior](DATA_MODEL.md).
- **401/403** — Check individual tokens, owner, approver membership and source permissions. **409** — Inspect pending workflows, active requests and idempotency keys. **413/415** — Check size, content and format. **503** — Check configuration, migration state, storage readiness and embedding download access. **504** — Check model timeouts and upstream connectivity. Retry interrupted workflows via the existing workflow endpoint. Never replay a write with a new key solely because a response was lost.
- **Index cleanup** — After 202 deletion or interrupted indexing, retry the deletion or run `python -m services.ai_agent.reconcile_documents` and `python -m services.ai_agent.reconcile_memory` in the configured API environment. Review [MCP recovery](MCP.md) for tool outages.

## Git Agent operations

See the [Git release checks](git-agent/RELEASE.md) and [managed local setup](WEB.md#managed-local-actions). Start with an empty target list and a read-only mount. The test stack uses disposable repositories. Real Git stores and local mirrors are external to the Compose backup above. Include their refs and objects in the same quiesced backup. Review subjects, project boundaries, approved refs and content categories before reconnecting.

### Rotate or revoke

1. For urgent revocation, remove the target or writer on all workers, drain requests and stop scheduled sync. Disable the affected profile or remove assignments as appropriate. Disable compromised credentials at their issuer immediately.
2. For routine rotation, issue a replacement read-only provider credential. Replace the secret behind the same AI_GIT_TOKEN reference in the secret manager and restart all API and worker processes. Never paste credentials into Chat, policy JSON or logs. Test connection and confirm a scoped read with a permitted identity and denial with another. Revoke the previous credential. A different credential alias requires a matching deployment target and repository connection.
3. Rotate individual API tokens separately. Remove unused approver and writer identities. Review saved policies after any identity change. Recheck schedules and reindex if policy revisions changed.

### Investigate and recover

Check Git Overview, System status, System logs and Documents for denials, provider errors, sync lag and indexing failures. Use repository action history for writes. Alert on uncertain actions or dispatches older than the request timeout. Operators with authorized database access can inspect metadata without printing proposals.

```sql
SELECT project, repository_id, action_id, skill, status, decided_at
FROM ai_git_actions
WHERE status = 'uncertain'
   OR (status = 'dispatching' AND decided_at < now() - interval '5 minutes');
```

Pause new work on an affected target. Preserve the action ID and events. Compare refs, reviewed commit, staging or review rows and mirror independently. Use **Verify without retry** under the original owner after restoring authorized access. A mismatch keeps the repository blocked. For a confirmed non-execution or conflicting ref, retain the block and escalate for audited operator repair. Never replay the approval, clear a lock on a guess, force push or overwrite an external ref from an old database snapshot.

For rollback freeze all writers, keep the failed instance for investigation and switch to the known good image with its matched database, vector data and originals. Keep managed targets disconnected. Reconcile any external effects since backup and invalidate outstanding approvals before enabling traffic. Confirm prior chats, checkpoints, token totals, search citations and denial checks on an isolated restore. Re-enable read access first. Require fresh policies and fresh approvals for writes.

For [React/Node.js release checks and recovery](react-node-agent/RELEASE.md), keep live grades outside the application. Resolve uncertain private staging operations before disabling their target.
