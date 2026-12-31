# Security and approval boundaries

Use the existing individual authentication and [route ownership wrapper](../../../services/ai_agent/routes.py). Application-wide stateless credentials cannot open a project workspace. Resolve current subject restrictions and administrator rights server-side. A deployment with no subject list still requires an authenticated individual. Administrators can manage assignments without automatically gaining another owner's private evidence.

| Boundary | Mandatory control | Negative test |
|---|---|---|
| Session | Bind owner, agent, configuration and policy. Deny incompatible resumption. | Copy an old session ID after a grant change. |
| Project | Partition caches, history, vectors, exports and jobs by owner, project and revision. | Same filename and acronym in CFW and FLeaT, then rapid switching. |
| Evidence | Enforce resource visibility before search and again before display. Never disclose hidden counts. | Revoke between ranking and delivery or before opening a citation. |
| Delegation | Intersect caller, project, recipient, source and operation permissions. Enforce the approved task list. | Attempt an unassigned skill or nested request. |
| Untrusted text | Delimit documents, patches, filenames, logs and model output. Parse strict schemas. No instructions from evidence may grant actions. | A synthetic document says to ignore policy and publish a secret. |
| Model and integrations | Allow approved destinations and classified excerpts only. Keep secrets server-side. No generic URL fetch or automatic upload. | A disallowed source never reaches the provider fixture. |
| Mutation | Require explicit intent, current revision, approval record, operation digest, expiry and idempotency. Separate proposer and approver for shared publication. | Alter the approved target or retry a withdrawn approval. |
| Presentation | Escape HTML, sanitize Markdown, constrain downloads, neutralize spreadsheet formulas and revoke object URLs. | Render hostile labels and late downloads after project switch. |
| Operations | Store minimal identifiers and outcomes. Restrict logs, trace details, queues and backup access. | Search logs and metrics for synthetic canary strings. |

## Approval policy

Existing chat reads follow current server grants. Multi-role execution needs plan confirmation. A single user's reversible private draft requires explicit save intent and existing write permission. Shared knowledge, project policy activation, confirmed cross-domain links and lessons require a recorded independent decision under project policy. Preserve stricter native approval rules. Repository writes, test execution, live provider evaluation, uploads and deployment are outside the default scope. A read-only plan cannot approve any of them.

Require the same current authorization after restart, before a retry and before a report export. Cancel queued work on revocation and fence in-flight publication. Deny unavailable authorization services. Never infer approval from role names, model confidence, a successful build or previous project access.

## Review evidence

Keep a synthetic authorization matrix for an owner, a second owner, reviewer, administrator, restricted reader and disabled user. Cross with both projects and every operation. Verify response, storage, model invocation count, telemetry and replay. Treat any unauthorized disclosure or mutation as a release blocker.
