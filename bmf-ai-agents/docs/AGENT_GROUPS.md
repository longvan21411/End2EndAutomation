# Agent groups

The [UI/UX specialist](ui-ux-agent/IMPLEMENTATION_STATUS.md) uses the internal role `ui_ux`. Assign `ui_review` explicitly to an enabled User Agent. Existing profiles retain their original grants. Configure [layout probes, UX tasks and design tools](ui-ux-agent/EVALUATION.md) separately. Chat advice alone cannot run inspections, approve baselines or export proposals.

The [React/Node.js Expert register](react-node-agent/IMPLEMENTATION_STATUS.md) tracks the 24 registered skills and remaining roadmap work under `react_express`.

The [Git Agent register](git-agent/IMPLEMENTATION_STATUS.md) distinguishes verified capabilities from planned work. See [repository setup](WEB.md#connect-an-approved-repository) for live reads.

Open **Agent Management** to inspect the two groups. The **System Agents** tab shows registered internal roles, source files, dependencies, skills and versions. **User Agents** lists selectable profiles and their assigned system roles. Administrators also see disabled or restricted profiles. Registration describes the loaded code. Check System status for dependency health.

The cards summarize your retained workflow history across versions. A System Agent counts node executions, including retries. A User Agent counts workflows. Known tokens sum recorded BMF and MiniLM usage. A dash indicates missing measurements. Expand **Execution history** for the ten latest records. Select a record to inspect the workflow in Agent activity. Summed step times can exceed elapsed time when nodes run concurrently.

## Inspect a System Agent

Open **Agent Management → System Agents → Git Agent → View details**. Choose a User Agent to inspect its permissions. **Registered** counts skills defined in source control, **Granted** counts the selected profile's assignments and **Effective for you** applies account access and tool permissions for a new session. Resource checks and required approvals still apply. Existing sessions keep their version checks.

- **Overview** shows the implementation, dependencies and your activity across User Agents. **Token usage** opens the selected role in Agent tokens.
- **Skills** searches registered IDs and shows the effect, approval requirements and available contract details.
- **Permissions** compares visible profiles. Administrators can choose **Configure** on an editable profile, enable Git, review the workflow preview and save. Open a new conversation with that User Agent. Git remains internal.
- **Repositories** lists configured connections and separate [managed actions](WEB.md#managed-local-actions). Existing profiles and repository policies are read-only by default.
- **History** links your executions to Agent activity and System logs. Administrators can compare and restore versions of the selected managed profile. A restore applies to its entire configuration.

### Git knowledge and indexing

For committed code and configuration, use the separate [source snapshot workflow](WEB.md#index-a-git-snapshot) with the explicit `git_repository_index` grant. Document review has its own permissions.

Choose **Git Agent → View details** and a User Agent with `git_review`. The profile must be selectable by your account. The system lists authorized candidates even before anyone reviews them. The coverage count includes only reviewed active revisions.

1. For general references, choose **General Assistant → Indexing** and upload a PDF, Markdown or text file. For project policies use **Configure → Project documents** to upload or assign a document. Enable its Research source and Git, review account access and save. Personal files remain private to the uploader.
2. Open **Knowledge** to inspect the first page or line locator, extracted previews, access scope, active revision and review coverage. An administrator can expand **Review revision**, choose the topic, enter the responsible team or source owner and confirm permission to use the document. Review only after verifying the original. The review applies to this profile and revision. Classification does not grant access or change which assigned sources Chat searches.
3. Open **Indexing** for actual status, active chunks, MiniLM tokens and failed attempts. Reindex your own documents here. A replacement affects every profile using the same document ID. A successful revision needs a new review. A failed attempt keeps the earlier active revision and its review. Repository files use the [operator indexing process](RAG.md#index-approved-repository-files).
4. Start a new project chat and ask a Git question about a policy you can verify. Check the cited revision and location. Repeat with an account lacking the document. An evidence-only profile should report insufficient evidence. See [the CFW pilot](AGENT_KNOWLEDGE.md#cfw-pilot-with-current-features).

No general reference corpus or private project policies are installed by this feature. Only upload materials approved for indexing and model use.

## Find and inspect a User Agent

Open **Agent Management → User Agents**. Search by name, ID or internal role and filter by Chat availability. **Available** means the current account can start a chat. Administrators can also see **Restricted** profiles assigned to other accounts and **Disabled** profiles. The dashboard counts visible profiles and your own retained sessions, including empty conversations. Only the signed-in account's usage appears, even for administrators.

Choose **View details** to read the full instructions, check skills and execution limits, inspect accessible document names and indexing status, and review activity. The configured document count can exceed the number of sources you can read. Expand **Execution history** to open a workflow. The version label is the first eight characters of the configuration version. Administrators can inspect the allowed accounts of editable profiles.

In Chat, open the agent button beside the attachment and source controls. Search by name or ID. Choose the information icon to preview an assistant, its knowledge, skills and a suggested prompt. Close the drawer to keep the same draft and conversation. **View full details** opens Agent Management. **Start new chat** starts a separate session, including when previewing the current assistant.

## Monitor a User Agent

Open **Agent Management → User Agents → View details**. For a selectable agent, the following views show your retained history across configuration versions. Administrator access does not expose another account's history.

- **Overview** shows configuration, usage and recent execution history. The routing diagram shows possible paths.
- **Conversations** lists your sessions in descending update order. Select one to read its saved messages, version and accessible citations without switching the active chat.
- **Activity & traces** lists prompt previews, status and executed roles. Choose a prompt for the recorded LangGraph path, attempts, step outcomes, timing, available input/output snapshots, issues, saved reply and visible evidence. Summed step duration can exceed elapsed time when work overlaps. **View activity** and **Prompt tokens** open the full reports for that workflow.
- **Show system logs** opens the prompt's timeline with severity filters, pause and JSON export. Logs refresh every three seconds. The refresh button above the tabs reloads the selected record or list.
- **Token usage** groups the existing workflow ledger by provider and System Agent. Steps count distinct recorded events. Calls count provider and local invocations. Zero-cost step markers are not calls. Missing measurements appear as a dash when no counts are known. Standalone document indexing is excluded because documents can serve several agents.

## Agent Playground

Administrators can test a saved assistant under **Agent Management → User Agents → View details → Playground**. To test unpublished changes, open **Create User Agent** or **Configure**, fill in the profile and expand **Playground → Test draft** above the save controls. Enter a test prompt and select **Run test**. You can leave **Enabled for Chat** off while evaluating a draft. The current and draft account lists must both allow you. New agents only have a draft list.

Each run creates one isolated turn with the selected configuration, current account permissions, real LangGraph routing and normal metering. Real BMF and embedding calls can incur usage. The test cannot propose an action, schedule a job or resume a stored draft. It never publishes a profile. **Save agent** remains a separate action. Changing the draft after a run marks that result as belonging to the earlier configuration.

Check the recorded answer, failure message, version, elapsed time and measured BMF and MiniLM counts. Expand **Retrieved document excerpts** to read the actual matched chunks from this run. Retrieval can find more chunks than the final answer cites. **Recorded workflow** shows the executed steps, durations and available input/output snapshots. **Show system logs** opens the live audit timeline. A project without accessible evidence may return an insufficient-evidence answer without calling BMF.

Test sessions, prompts, configuration snapshots, workflow events and usage persist for auditing. Look for **Playground** in Agent activity or System logs. Global token reports include the recorded calls once. Normal Chat history, user profile statistics and the per-agent monitoring tabs exclude tests. If a request is interrupted, inspect Agent activity before starting another billable test.

## Version history and rollback

Agent administrators can open **Agent Management → User Agents → View details → Version history** for an editable profile, including a disabled one. General Assistant and profiles supplied by `AI_USER_AGENTS` remain deployment-managed.

1. Review the revision, operation, account, time, enabled state and abbreviated configuration version. The first edit of a built-in project preserves the original default as revision 0. Profiles already saved before migration 017 start with the current known revision. Playground tests and unsaved edits never appear as revisions.
2. Choose **Compare** on a previous revision. The current settings appear on the left and the selected settings on the right. Check instructions, access, assigned document IDs, skills and execution limits. Select **Include unchanged fields** for the complete comparison.
3. Select **Restore revision** and review the resulting Chat access. **Cancel restore** leaves the profile unchanged. **Confirm restore** immediately applies the saved settings as a new revision. The source revision remains available. To undo a restore, select the revision active immediately before it.

The server checks the current revision and validates settings against today's registry and document permissions. Refresh Agent Management after a conflict. Restoring does not replace Python code or document content. Newly reassigned documents must still be indexed and accessible to the administrator. Knowledge retrieval always checks the caller's access. Incompatible settings must be reconfigured manually.

Conversation records and usage remain unchanged. A chat with a different configuration stays read-only. A matching configuration can become usable again if the account still has access. Complete pending approvals before changing a profile.

## Manage assistants in the browser

1. Set `AI_AGENT_ADMINS` to comma-separated account IDs from `AI_AGENT_USER_TOKENS` in the local environment. Leave it empty for read-only access. Use account IDs, never tokens. Recreate the API container after changing the administrator list with `docker compose --profile ai up -d --no-deps --force-recreate api`. Confirm the dashboard says **Agent administrator** for that account and **Read-only access** for an ordinary account.
2. In **Agent Management → User Agents**, select **Create User Agent**. Enter a stable ID, display name, project instructions and permitted accounts. New profiles default to the creator's account.
3. Choose skills. For a document-only assistant, clear the chat skill, select knowledge or repository, and assign indexed documents. Account permissions still apply. Leave mutations disabled unless the project needs them.
4. Set the execution limits. Check **Chat preview** for your own access and expand **Review configuration** to verify the draft before saving. This preview makes no inference request. Save the profile. The profile becomes available immediately to its allowed accounts when enabled. Select **Chat with** to start a separate conversation.
5. Use **Configure** to change a managed profile or disable it. A stale revision returns a conflict. Reopen Agent Management before retrying. Finish pending approvals before changing configuration since the previous chat version will no longer run.

General Assistant and explicitly deployed `AI_USER_AGENTS` entries are read-only in the UI. Administrators can configure both default project agents when no explicit override exists. A deployment entry takes precedence over a database profile with the same ID. Administrators can edit all database profiles, including their access lists. This permission grants no additional chat history, document access or action approval privileges.

## Project knowledge

Follow the [CFW pilot guide](AGENT_KNOWLEDGE.md#cfw-pilot-with-current-features) to select sources, test citations and verify access before sharing a profile.

Open **View details → Configure → Project documents**. Select existing indexed sources and their matching Research skills, or upload a PDF, Markdown or text file up to 20 MiB. Uploads immediately index into your personal Documents and select the matching skill and document in the draft. Duplicate uploads reuse the existing index. Canceling discards draft assignments but keeps the indexed file. **Save agent** applies the selection.

Expand **Preview** to inspect stored excerpts, indexing status, chunk count and measured MiniLM embedding tokens. Unknown means no measurement was recorded. Previewing a file does not embed it again. The Chat composer warns when no assigned indexed revision is available to your account for the selected source. This check uses the catalog at load time. Retrieval checks permissions again at execution. Evidence-only projects can still return an insufficient-evidence reply.

## Assign System Agents and skills

Open **Configure → System Agents and skills**. Planner, Reviewer and Response are required. Enabling Git initially selects only `git_review`. See [repository access](WEB.md#connect-an-approved-repository) for separately assigned read skills. For a role with multiple skills, choose each permission explicitly. Selecting an individual skill also enables its role. Clearing the last skill disables that role. Disabling a role clears all of its skills. Review the draft before saving.

Keep Research with a source or Tool with chat enabled. Match each assigned document to its research scope. General Assistant keeps exclusive access to account memory and lessons. Registered permissions still depend on account access and human approval where required.

**LangGraph routing** shows the permitted roles in the current draft or saved profile. Expand **Dependencies by role** for service and module requirements. The planner can select parallel research, API and lookup tasks, a domain specialist, or another permitted path. Review and response follow the selected path. Use **Agent activity** to inspect a specific execution and **System status** to check service availability.

## System Agents

[LangGraph](../../services/ai_agent/workflows/graph.py) routes a prompt, checkpoints the run and records each role's activity. Each module declares its own available skills.

| Module | Stored role | Workflow steps | Responsibility |
| --- | --- | --- | --- |
| [Planner](../../services/ai_agent/agents/system/planner.py) | `planner` | `plan_turn` | Route the request to permitted specialists |
| [Research](../../services/ai_agent/agents/system/research.py) | `research` | `research`, `retrieval` | Retrieve evidence and draft grounded answers |
| [API](../../services/ai_agent/agents/system/api.py) | `api` | `api` | Read Flask probes |
| [Tool](../../services/ai_agent/agents/system/tool.py) | `tool` | `lookup`, `tools`, `execute` | Run permitted chat tools and lookups |
| [Reviewer](../../services/ai_agent/agents/system/reviewer.py) | `reviewer` | `review` | Check evidence and operation results |
| [Response](../../services/ai_agent/agents/system/response.py) | `response` | `respond` | Assemble the final answer |
| [Excel](../../services/ai_agent/agents/system/excel.py) | `excel` | `excel` | Review formulas, references and transformations |
| [Git](../../services/ai_agent/agents/system/git.py) | `git` | `git` | Interpret diffs, history and conflicts |
| [CI/CD](../../services/ai_agent/agents/system/cicd.py) | `cicd` | `cicd` | Diagnose build, test and release jobs |
| [.NET](../../services/ai_agent/agents/system/dotnet.py) | `dotnet` | `dotnet` | Review SDK, restore and build settings |
| [React/Node.js](../../services/ai_agent/agents/system/react_express.py) | `react_express` | `react_express` | Review React UI, Node.js runtime and Express request handling |
| [C#](../../services/ai_agent/agents/system/csharp.py) | `csharp` | `csharp` | Review C# types, async and lifetime behavior |
| [C++](../../services/ai_agent/agents/system/cpp.py) | `cpp` | `cpp` | Review ownership, resource lifetime and build failures |
| [UI/UX](../../services/ai_agent/agents/system/ui_ux.py) | `ui_ux` | `ui_ux` | Review interface design and usability |
| [Requirement](../../services/ai_agent/agents/system/requirement.py) | `requirement` | `requirement` | Review requirements for clarity, consistency and testability |

LangGraph calls the modules directly. [team.py](../../services/ai_agent/agents/team.py) keeps the original imports available. Keep role IDs stable for historical logs and token reports, and step names stable for checkpoint recovery. The `approval` step pauses for human input.

### Requirement review

In **Agent Management → User Agents**, edit an enabled project such as CFW. Select **Requirement → requirement_review**, assign accessible project documents, save and start a new chat with that User Agent. General, CFW and FLeaT receive no automatic grant. The default project policy requires document evidence. Profiles that separately permit chat can also review supplied text with document search off.

Try “Review these requirements for Git access” to request a requirement review. “Explain Git requirements” stays with Git when authorized. The review can suggest wording and ask for missing evidence. It cannot approve changes, save requirements or run tools. Check **Agent activity** for the selected role and **Agent tokens** for usage. Remove the skill and save to revoke access. Start a new chat after changing the profile. See the [Requirement register](requirement-agent/IMPLEMENTATION_STATUS.md) for later capabilities.

For [reviewed references](requirement-agent/KNOWLEDGE.md#phase-03-operating-guide), assign `requirement_search` or `requirement_summary` with Research → `knowledge`. These local actions keep source text out of BMF chat. Use a [project profile](requirement-agent/KNOWLEDGE.md#phase-04-project-profiles) to pin terms, decision authority and permitted reference revisions.

For [private draft extraction](requirement-agent/EXTRACTION.md#phase-06-operating-guide), grant `requirement_extract` alongside `requirement_review` and Research → `knowledge`. This enables explicit API actions. Chat cannot publish or approve drafts.

The [Requirement workspace API](requirement-agent/QUALITY.md#phase-09-conflict-reports) has separate grants for conflicts, questions, specifications and stories. Assign dependency analysis under the Requirement role for requirement graphs. The React/Node.js grant with the same name applies only to code. Before generating a specification, confirm that the named reviewer may see all selected evidence.

### React/Node.js review

Open **Agent Management → System Agents → React/Node.js Agent → Skills**. Select a User Agent to inspect its effective access. Authorized editors can assign `web_review` to a project profile. Save the revision and start a new conversation with that User Agent. The default project profiles still require authorized evidence.

For [static repository analysis](react-node-agent/PROJECT_PROFILES.md#static-analysis-at-a-pinned-revision), assign `typescript_analysis` or `dependency_analysis` separately with Git tree and file access. The scoped API uses those grants. The [six React analysis reports](react-node-agent/REACT_ANALYSIS.md) and [six Node.js and Express reports](react-node-agent/NODE_ANALYSIS.md) can also be granted individually with Git tree and file reads.

For a [request trace](react-node-agent/API_TRACING.md), grant `api_contract_review` and Git tree and file access. Add `express_route_analysis` to include matching server routes.

Grant [browser_debug](react-node-agent/BROWSER_DEBUG.md) separately for explicit Playwright jobs against approved disposable builds. The API queues work for a dedicated worker.

Try “Explain Node.js event loop behavior” or “Review React/Express middleware”. A bare “node” does not select this specialist. The review is tool-free. All 24 skills are registered. [Change review, tests and patch proposals](react-node-agent/REVIEW_AND_VERIFICATION.md) require separate explicit API calls and project grants. See the [phase register](react-node-agent/IMPLEMENTATION_STATUS.md).

## Configure User Agents

General Assistant keeps existing account access. An unset or empty `AI_USER_AGENTS` also provides **CFW Agent** (`cfw`) and **FLeaT Agent** (`fleat`). Each project starts with an empty document list. Assign evidence separately in Agent Management. Both agents require project evidence to answer. An explicit JSON array replaces the default project list. Use `[]` to omit both defaults. Database profiles remain available.

1. Index a project document under Documents. Copy its `document_id` from Data Explorer → PostgreSQL → ai_documents.
2. In the local deployment's `.env`, replace the example UUID and subject below. Keep the JSON on one line.

```dotenv
AI_USER_AGENTS='[{"id":"cfw","name":"CFW Agent","instructions":"Answer only CFW project questions using authorized evidence.","subjects":["alice"],"documents":["00000000-0000-0000-0000-000000000001"],"skills":{"planner":["route"],"research":["knowledge"],"reviewer":["verify"],"response":["compose"]}}]'
```

3. Apply migrations and restart the API workers. For Compose, run `docker compose --profile ai up -d --build --no-deps --wait api`.
4. Start a new CFW chat and ask about the document. Check citations and **Agent activity**. Select General Assistant to return to the original chats.

The [registry](../../services/ai_agent/agents/registry.py) validates unique IDs, roles and skills. Omit `subjects` to allow all individual accounts. Instructions are visible to authorized users. Keep credentials out of them.

- Each assistant requires planner, reviewer and response plus research or the tool role's chat skill. Omitted roles and skills are unavailable. For example, adding `"tool":["chat","calculator"]` enables ordinary model chat and calculator access within account permissions. Omit chat for evidence-only fallback. Add `"api":["health"]` for the health probe.
- Research accepts `knowledge` for personal files and `repository` for repository documents. Project retrieval requires both an assigned document ID and current account access. Assigning a UUID never grants another user access to a personal upload. Use authorized repository documents for shared evidence.
- The server binds `agent_id` at session creation. Send only the session ID and message on later turns. Editing instructions, documents or skills requires a new session. Removed assistants cannot run again. Owners retain historical records. Shared saved memory and lessons are exclusive to General Assistant.
- Project instructions guide model behavior. Permission checks constrain data and operations. Deterministic probes and lookups use their assigned skills directly, so grant only operations appropriate for the project.

## Registry and execution policy

The [skill registry](../../services/ai_agent/agents/skills.py) keys each capability by role and name. For example, the API health probe and the Tool health function have separate grants. `GET /api/ai-agent/agents` returns system module versions, skill assignments, approval requirements, and the caller's available profiles with configuration versions and limits.

Add these optional fields beside `skills` in a profile.

| Setting | Default | Behavior |
| --- | --- | --- |
| `max_attempts` | 3 | Integer from 1 to 3, including the initial workflow run. An approval decision starts a new attempt budget. |
| `model_timeout_seconds` | 120 | Positive number up to 120. Each model call uses the lower of this limit and the deployment's BMF timeout. Provider retries are separately bounded by BMF settings. |

The [contracts](../../services/ai_agent/agents/contracts.py) validate the workflow identity, step, attempt, typed state and permitted output fields. A specialist cannot overwrite another role's output or approve a mutation. Contract failures stop the workflow. Transient model or retrieval errors can resume through the workflow retry endpoint while attempts remain. Local reads and probes have a one-second timeout. Timeouts apply to individual operations, not the entire chat turn.

The planner can dispatch document research, API probes and an item or product lookup in parallel. Each writes separate state fields. Review checks evidence against the current account, project, source and revision. Response rechecks citations and combines verified results with any missing evidence or failed operations. To exercise this path with General Assistant, index README.md and ask “Show deployment documentation from the README, check all three live probes and look up item 2.” Inspect the six role events in Agent activity.

The rename skill requires an explicit proposal, an authorized owner decision, and a matching approval record locked at execution. Rejection skips execution. A retry after commit uses the stored execution timestamp to prevent duplicate changes.

## Updating an agent

Change the server profile or increment a module's `VERSION` for an incompatible behavior change. New sessions pin the profile, role versions and assigned skill metadata in PostgreSQL. A change to that snapshot requires a new chat. Existing messages remain readable to their owner. For sessions created before migration 012, the original profile binding remains in effect. The current account permissions are always checked independently.


## Read-only domain assistance

New General Assistant sessions can use the seven specialists. General sessions pinned to the earlier six-role version retain that policy. Start a new chat to opt into the new roles. Projects must explicitly grant each skill in Agent Management. For example, select Git → `git_review` on a CFW profile and assign accessible project documents. The user selects CFW Agent in Chat.

The [dispatcher](../../services/ai_agent/agents/domains.py) chooses the earliest matching authorized domain in the message, preferring a longer match at the same position. Explicit actions, existing probe plans and personal memory keep their original paths. Each domain runs as a named LangGraph node, followed by review and response. The node uses the existing retrieval policy and BMF inference under its own metering scope. It cannot execute shell commands, access a live repository, invoke a deployment, open Excel workbooks or run generated code. Supply excerpts or authorized indexed evidence. Supported uploads are unchanged.

| Skill | Example prompt |
| --- | --- |
| `requirement_review` | Review this requirement for ambiguous acceptance conditions. |
| `ui_review` | UI/UX critique of the checkout layout and feedback. |
| `formula_review` | Why does my Excel XLOOKUP return #N/A? |
| `git_review` | Explain this Git rebase conflict. |
| `pipeline_review` | Which CI/CD pipeline stage failed in this log? |
| `dotnet_review` | Explain this .NET restore warning. |
| `web_review` | Why does this React request reach Express twice? |
| `csharp_review` | Review this C# async method. |
| `cpp_review` | Explain the lifetime of this C++ reference. |

For verification, inspect the actual workflow in Agent activity, then compare its event IDs and provider usage in Agent tokens. An evidence-only project without matches returns an insufficient-evidence response without making a model call.

See the [React/Node.js dashboard](react-node-agent/DASHBOARD.md) for project-aware reports, test jobs, lesson reviews, private staging and local component evaluations. See the [release decision](react-node-agent/RELEASE.md) before considering production use.
