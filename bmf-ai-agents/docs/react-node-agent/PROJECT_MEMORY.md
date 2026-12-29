# React/Node.js project memory

## Refresh

Admin publication of reviewed, commit-pinned official sections continues through the [official sources API](KNOWLEDGE.md). Re-submit a reviewed publication to refresh the same section. A new framework version remains a separate source for compatibility. Retire obsolete versions explicitly. Duplicate active publications reuse their index.

Use the existing project Git repository sync API and scheduled worker for source and manifest changes. The Git refresh lease now [refreshes web projections](../../../services/ai_agent/agents/web_memory.py) for the triggering owner when the project grants Git tree and file reads and web_review or dependency_analysis. An unchanged revision reuses valid projections. The profile, dependency graph, sync completion and Git publication commit together. A failed update leaves the last valid publication visible in sync status. Other owners and specialized reports rebuild on authorized reads. The snapshot key prevents serving a previous revision as current. Git indexing owns embedding charges.

## Reviewed fixes

Apply migration 030. Use individual credentials under `/api/ai-agent/agents/{project}/react-node` with web_review and live Git tree and file access. The author must also retain all [verification grants](REVIEW_AND_VERIFICATION.md#patch-generation-and-verification).

- POST `lessons` with run_id of your verified patch, consent true and optional days (1–90, default 30). Submit while the job is accessible. Only structured diagnosis, resolution, risk, provenance, digests and case outcomes survive job cleanup.
- GET `{repository UUID}/lessons/{ref}` for the review queue. A different authorized agent administrator can POST `lessons/{lesson UUID}` with action approve, reject, rollback or withdraw and an existing Git lesson decision reason. Each decision records reviewer and time. Approval supersedes the previous publication for the path. Rollback restores a valid direct predecessor.
- GET `{repository UUID}/approved/{ref}` for explicit lesson retrieval. Only unexpired published records matching live policy and head are returned. A refreshed commit needs new verification. No raw chat imports, automatic publication, additional embeddings or implicit Chat injection.
