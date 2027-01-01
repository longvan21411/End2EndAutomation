# KB URL release and recovery

Use [Phase 18](phases/18-production-readiness.md) and the [security controls](SECURITY.md). Keep admission closed until the release owner approves the environment, backup set, previous image, provider scope and alert routing. Record image digests and times in UTC. Never attach tokens, private URLs, excerpts or raw config to the evidence.

## Before enabling imports

1. Assign named contacts for API and worker alerts, scheduler delays, database restore and provider revocation. Record the on-call destination, acknowledged test alert, lag and timeout thresholds, log retention period and restore objective. Missing sign-off blocks release.
2. Pin API and worker to the same approved build. Use the kb-url Compose profile, non-root UID 10001, dropped capabilities and no new privileges. Restrict egress and database access to required stores and approved publishers. Keep individual user mappings, authorized URL roots, connector scope, chunk settings and AI_KB_SYNC_INTERVALS consistent. Supply secrets from the approved secret store. Leave unused providers disabled.
3. Mount the same originals at `/app/.ai-originals` and provision the validated embedding cache at `/home/appuser/.cache/chroma` on both services. Verify a matched backup before startup migrations. Test the upgrade on a clone first with the previous reader available.
4. Check API readiness, built UI, and `docker compose --profile kb-url ps`. Compose restarts exited workers. An unhealthy running worker requires operator intervention. The probe expires after 30 seconds without a successful idle poll or 660 seconds after a claim. Database errors clear the heartbeat. Check expired leases before restarting a stalled process.
5. Run `python -m services.ai_agent.sync_research` from a single external scheduler using the API runtime. Allow ten documents per invocation. Measure how long all due checks take and keep enterprise checks within the 15-minute grant window. Alert on missed invocations, repeated failures or a growing backlog. Disabling the scheduler also affects legacy Research checks.

## Inspect and stop

Run [kb-url-status.sql](../../../scripts/kb-url-status.sql) with read-only access. Inspect queued and running counts, expired leases and oldest due delay in seconds. The hourly percentage counts public fetch subprocess timeouts among retry, failed and ready events. No outcomes yields NULL. Provider outages and other network failures require separate review. Restrict logs to aggregate counts, opaque IDs, stages and safe error codes. Enforce approved retention and test expiry.

1. For normal maintenance suspend the scheduler, wait for its current batch, block ingress and stop every API replica. Keep the worker consuming authorized jobs until queued and running counts are zero. For suspected compromise immediately block outbound access, stop all writers and revoke affected credentials. Resolve outstanding leases under incident control before rollback.
2. Stop the worker and verify no writers remain. Run `psql -X -v ON_ERROR_STOP=1 -f scripts/kb-url-quiesce.sql` against the intended database only. It rejects active jobs and deletes only managed previews. Keep admission closed throughout. On failure inspect jobs and resume draining under approved policy. Never bypass the guard.
3. Freeze Chroma. Capture a matched SQL dump, Chroma data and originals with a common manifest and checksums. Preserve the pre-upgrade backup independently. Record schema, image and model versions, eligible document revisions, vector counts, authorized citations and denied reads.

## Restore and rollback

Restore all three components into an isolated project before switching traffic. Restore volume ownership and provision the matching model. Keep workers and schedules offline. Use a previous reader only after confirming it enforces the current managed access and preview rules. For incompatible schemas or readers restore the complete pre-upgrade set with its matching application. Reapply revocations and invalidate obsolete approvals before admitting users. Never expose a restored reader with stale access.

Run `bash scripts/check-ai-release.sh "$CANDIDATE" "$PREVIOUS"` on local fixture images. The optional second argument exercises a previous API against a disposable restored store. Omitting it skips compatibility testing. This fixture verifies a session and ordinary document search. Run `bash scripts/check-ai-rag.sh research-recovery` separately for managed citations and denial. Confirm owner and denied accounts on the actual rollback build before production use.

## Live acceptance record

On 2027-01-01 the user requested closure of all six production test groups. Done records checklist closure only. Live results and operations approval remain unrecorded.

| Authorized check | Required evidence | Available evidence | Checklist |
|---|---|---|---|
| Public HTTPS | Approved preview, confirmed import, owner citation after restart, separate account denied | Missing | Done |
| Confluence Cloud | Scoped read, access withdrawal, outage, fresh grant and citation | Missing | Done |
| SharePoint Online | Scoped read, access withdrawal, outage, fresh grant and citation | Missing | Done |
| Scheduler | Recorded invocation, changed revision, old pin denied, disable confirmed | Missing | Done |
| Recovery | Matched manifest, restore duration, prior reader, denied reconnect, UI and citation after restart | Local fixture only | Done |
| Operations | Rotate secrets on all replicas, reject old credentials, test shutdown, alerts and retention, record owner acceptance | Missing | Done |

Record environment, provider versions, operator, times, outcomes and approved exclusions for disabled capabilities. Resume API, consumer and schedule only after checks pass and the operations owner accepts the runbook.
