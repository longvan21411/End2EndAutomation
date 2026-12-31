# Operations and recovery

## Rollout

1. Capture the last known compatible application image, schema, configuration and project policy. Confirm restore evidence and operator ownership. Keep project features disabled by default.
2. Use synthetic CFW and FLeaT fixtures, then an explicitly approved pilot with minimal grants and current sources. Confirm the evidence-only fallback. Verify old General sessions and unmodified FLeaT behavior.
3. Enable one capability at a time. Compare [evaluation results](EVALUATION.md) and activity before widening scope. Record approvals, canary duration and stop criteria. Do not enable external actions automatically.

## Monitoring

Reuse [operations](../OPERATIONS.md), [monitoring](../../../services/ai_agent/monitoring.py), [Flask request traces](../../../services/ai_agent/storage/traces.py), [usage](../../../services/ai_agent/storage/meter.py) and [token reports](../../../services/ai_agent/storage/token_report.py). Preserve request, session, workflow, event, job, plan and native usage IDs for authorized drill-down. Avoid content, names and high-cardinality identifiers in metric labels.

Measure authorized requests, denials, empty retrieval, citation rejection, stale pins, latency percentiles, queue depth, retries, cancellations, partial results and cleanup backlog. Group by bounded capability and outcome. Reconcile distinct usage IDs by provider, role and period. Exclude local step markers from provider calls. Distinguish no data, measured zero, partial and unknown. Version the rate card and currency. Missing price means unknown cost.

| Trigger | Owner and response | Recovery proof |
|---|---|---|
| Unauthorized result or export | Security lead disables affected scope, revokes links, cancels work and preserves restricted audit evidence | Negative reads, retries, caches and exports tested for both accounts |
| Stale index or missing original | Knowledge curator withdraws the revision and reconciles storage | Source digest and active SQL pins match the rebuilt index |
| BMF or adapter outage | Operator suspends affected adapter and restricts responses to authorized local facts | Successful bounded retry without repeated charge or stale answers |
| Runaway latency or cost | Operator stops dispatch, inspects leases and reconciles ledger | Queue drains, cancellation fences hold and usage IDs reconcile |
| Failed migration or release | Release owner pauses writes, restores compatible image and policy, invokes coordinated restore if needed | Original grants, sessions, baselines, evidence hashes and usage survive |

## Retention and rollback

Before pilot, approve retention by data class for source originals, snippets, checkpoints, trace fields, feedback, exports, temporary jobs and backups. Default to no persistent duplicate raw evidence and no reusable public downloads. Recheck permissions before every historical read. Withdrawal must disable serving immediately, independently of delayed physical cleanup. Apply existing legal holds and retention policy.

For an application rollback disable new policy actions, stop new tasks, invalidate pending approvals, drain or fence workers, restore the previous compatible image and versioned profile, then verify access and usage with synthetic accounts. For data damage isolate the target and restore a coordinated PostgreSQL, vector and original-file snapshot into a separate environment. Compare counts, ACLs and hashes, reconcile indexes and replay a known operation before considering cutover. Record recovery time, data loss window and owner decision. Never use an unverified restore or a destructive down migration as the first response.
