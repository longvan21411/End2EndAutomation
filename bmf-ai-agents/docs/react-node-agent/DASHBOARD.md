# React/Node.js management dashboard

Open **Agent Management → System Agents → React/Node.js Agent** and choose a User Agent. The selected project and view are in the URL. For example, `/ai/#react-node=Knowledge&project=general` opens the General Assistant knowledge view after authentication. Use Tab and Enter to activate controls. Refresh view reloads live records. Switching profile, revision, repository or ref discards the previous report.

| Tab | Access and behavior |
|---|---|
| Overview, Skills, Permissions | Inspect the role, module, budgets, registered capabilities and effective grants. The summary of Chat activity spans User Agents. |
| Settings | Administrators configure editable User Agents, compare revisions and restore a saved version. Deployment-controlled profiles remain read-only. |
| Knowledge | Requires web_review. Filter current assigned sources by name, review state or version. Open details for timestamps, chunk counts and metered indexing tokens. [Official publication](KNOWLEDGE.md) stays admin-only. |
| Projects | Requires web_review and assigned Git tree and file reads. Inspect the selected ref, paths, SHA and package versions. Admin sync actions also require Git indexing and synchronization. |
| Dependencies | Requires dependency_analysis. Expand import edges, resolved targets, callers and limitations. |
| Code Analysis | Select a granted analyzer. Search reports by symbol, severity, path or confidence. Change reviews also require a base ref, its SHA and diff permission. |
| Browser Debugging | Queue [chat-v1](BROWSER_DEBUG.md) using the zero-based POST trace index from API contract analysis. Requires an approved build, browser_debug and api_contract_review. |
| Test Execution | [Review and run generated tests](REVIEW_AND_VERIFICATION.md), inspect outcomes, propose a fix for an eligible failure and verify the reviewed diff. Successful proposals can be submitted for lesson review. |
| Lessons Learned | Inspect [verified evidence](PROJECT_MEMORY.md) and decision history. A second authorized administrator reviews candidates. |
| Execution History, Token Usage | Filter owner-scoped workflow attempts and metered calls by period and text. Open workflow logs or the role token report. Isolated jobs have their own tabs. |
| Managed writes | [Private staging](REVIEW_AND_VERIFICATION.md#private-staging) from Test Execution requires an opted-in local target and human approval. |
| Evaluations | Administrators with web_review can run [local component checks](RELEASE.md), inspect categories, cases, history and regressions. Live grades stay offline. |

The dashboard POST at `/api/ai-agent/agents/{id}/react-node/dashboard` accepts view, optional search, offset and days, plus repo and ref for job and analysis views. Results page in tens. Jobs show only the current revision and configuration. Pending jobs on the displayed page refresh every 2.5 seconds. The existing owner-checked job API handles artifact retrieval and cancellation. Other tabs use the existing scoped profile, analysis, lesson and management APIs. Skill registration alone never authorizes execution.
