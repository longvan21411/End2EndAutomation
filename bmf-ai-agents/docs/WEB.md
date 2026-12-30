# BMF Agent web workspace

The [UI/UX Agent workspace](ui-ux-agent/REQUIREMENTS.md#management-workspace) is planned.

The [React/Node.js dashboard](react-node-agent/DASHBOARD.md) covers project analysis, jobs, private staging and local evaluations.

Use [System Agent details](AGENT_GROUPS.md#inspect-a-system-agent) for skill grants, effective permissions and history. The [Git Agent register](git-agent/IMPLEMENTATION_STATUS.md) tracks additional capabilities.

Open [the workspace](http://127.0.0.1:5000/ai/) after starting Flask or the Compose API. The original JSON home route remains at /. The [React client](../../web/src/main.tsx) uses same-origin requests to the [AI API](API_DESIGN.md). Flask serves the production Vite build. Only the static shell is public.

See the [workspace requirements and acceptance checks](phases/10-frontend.md) for expected behavior and test coverage.

## Configure access

Use Python 3.12, Node 24 with npm for local builds, and Docker Compose. From the project root, set POSTGRES_PASSWORD and AI_AGENT_USER_TOKENS in the ignored .env as described in [chat setup](CHAT.md). Keep existing settings. Use a distinct random individual token per person. Set AI_AGENT_APPROVERS to the comma-separated subject IDs allowed to decide their own rename requests. An owner without this permission cannot approve or reject a pending change.

Select **Connect** and enter the individual token. The workspace exchanges the token for a signed HttpOnly session cookie valid for up to eight hours. Reloading the same tab restores the connection and reopens the selected panel or chat. Session storage holds the panel name, tab, user agent and chat IDs, and Data Explorer selection. Local storage holds the theme and System logs level filters. Select **Disconnect** to clear the connection before leaving a shared browser. Keep the upstream BMF key and shared application token out of the web client. Use HTTPS outside loopback. The client requires a modern browser with secure-context Web Crypto.

[Configure BMF](BMF.md) for model-backed answers. To try the interface without model credentials, select **Check live probes** and press Enter. The [probe workflow](MULTI_AGENT.md) uses live in-process Flask checks. To include cited README excerpts, grant repository access and index the README as described in that guide. Product lookup needs [MCP permissions and a catalog](MCP.md).

## Local startup

Run these commands from the repository root with the project virtual environment available.

```sh
.venv/bin/python -m pip install -r requirements.txt
docker compose up -d --wait postgres chromadb
.venv/bin/python -m services.ai_agent.migrate
npm --prefix web ci
npm --prefix web run build
.venv/bin/gunicorn --bind 127.0.0.1:5000 --workers 2 --threads 2 --timeout 180 app:app
```

For frontend development, keep the API running at port 5000. Run `npm --prefix web run dev` in another terminal and open [Vite](http://localhost:5173/ai/). The development server proxies /api/ai-agent and the three application probes to Flask. Rebuild after editing to update the Flask-served version.

## Docker startup

```sh
docker compose --profile ai up -d --build --wait
```

The [Dockerfile](../../Dockerfile) installs locked npm dependencies in a Node build stage and copies the compiled files into the Python runtime. Compose applies migrations on API startup. Add `--profile mcp` alongside `--profile ai` for the optional catalog. Open /ai/ on the configured host port, which defaults to 5000. The first indexing operation may download the MiniLM model into the persistent model cache. See [RAG setup](RAG.md).

### Model gateway on Linux host loopback

Inside the default API container, `localhost` points to the container. If your model gateway listens only on the host's `127.0.0.1`, use the local Gunicorn startup above or opt into [the Linux Compose override](../../compose.host-bmf.yaml). The override shares the host network with the API, so it can reach other host services. It binds Gunicorn and the optional catalog to loopback. The catalog uses host port 5177 by default.

To enable the override, set `COMPOSE_FILE=compose.yaml:compose.host-bmf.yaml` in the ignored root `.env` and repeat Docker startup with your usual profiles. To restore container networking, remove that setting and repeat startup. Keep the model gateway running on the host.

## Using the workspace

- **[Agent Management](AGENT_GROUPS.md)** shows registered System Agents, selectable User Agents, dependencies, source paths, usage and execution history. Agent administrators can upload and assign project documents, preview indexed excerpts and token counts, select System Agents and skills, and inspect the proposed workflow before saving. Choose a User Agent here or from Chat. Follow the [CFW setup and evaluation guide](AGENT_KNOWLEDGE.md#cfw-pilot-with-current-features) to test project answers against approved sources. Administrators can run an isolated, metered [Playground test](AGENT_GROUPS.md#agent-playground) from the editor or the saved profile. Use **View details → [Version history](AGENT_GROUPS.md#version-history-and-rollback)** to compare and restore managed profiles. Open **View details** for your conversations, recorded workflow traces, per-prompt system logs and token usage by provider and role.
- **User Agent** in the Chat message box lists enabled assistants authorized for the signed-in account. Search by name or ID. Use the information icon for a preview without switching. **View full details** opens the profile. Each switch creates a saved conversation immediately, clears the previous draft and source selection, and filters Recent chats to the selected assistant. Reloading the same tab restores even an empty conversation. Choose a previous chat to resume that conversation. Older chats without an agent belong to General Assistant. If access is revoked, a reload returns to General Assistant without carrying over the project messages. Chats pinned to an earlier configuration remain read-only.
- **New chat** starts a draft. Sending creates the session. Enter sends, Shift+Enter inserts a line break. Choose automatic routing, a specific source, or chat only. Reopen recent chats from the sidebar. Expand a tool summary for its sanitized result. Citations identify the file and page or lines.
- **Documents** uploads, searches, reindexes and deletes personal files. Repository files are read-only. The paperclip also opens the file picker. After uploading or reindexing, review the active revision, chunk count, MiniLM input tokens, update time and the first three indexed excerpts with page or line references. Select a filename to reopen its indexing result. Indexing runs locally and spends zero BMF tokens. Duplicate uploads identify the original file and use no new tokens. Reindex older files to record missing counts. If a replacement fails, a previous active revision remains searchable. After indexing, choose a chat and select My documents to use the library. General Assistant can search owner files. Project assistants require an explicit document assignment.
- Open **Agent activity** from **Agent tokens** using **View activity** on a workflow. It is hidden from the sidebar. It shows each message’s first 240 characters and the agents that ran across sessions. Expand a message to compare all registered roles, their latest outcomes and cumulative durations across attempts. Filter by status and expand a row to see the workflow ID, attempt count, agent roles, steps, outcomes, durations and reported token usage. While any listed workflow is running or awaiting approval, the panel checks for changes every five seconds. An expanded workflow stays visible if its status changes. Use Refresh to load new workflows when the list is idle. Open chat takes you to the conversation.
- **Input & output** expands a recorded agent step in Agent activity, chat or Flask Requests. Agent activity shows the prompt preview for message-driven steps and the saved reply on the completed response step. These come from the chat. The structured log shows routing, retrieval counts, probe checks, tool statuses, approval execution, review decisions or reply statistics depending on the step. Older events and human approval events have no agent snapshots.
- **Approval and recovery** are available in an expanded activity row and in chat. The pencil requests a rename. Verify the proposed title before approving or rejecting. After fixing a service error, choose Resume workflow on the interrupted turn. These actions open the associated chat to show the result. A failed workflow has exhausted its retries and requires a new message. Deleting a chat removes its history and checkpoints.
- **Flask Requests** shows the latest 200 Flask AI requests for your individual account. Use **Send & trace** to create a new chat and send a real prompt. You can also filter existing requests by prompt preview, ID, route or status. Select a request to pin it or choose **Follow latest chat**. Pause stops automatic refresh. **Open chat** opens the saved conversation.
- **Download logs** saves a JSON snapshot of the loaded data in your browser. In Agent activity, expand a message and choose **Download workflow JSON** for its workflow and ordered events. In Flask Requests, choose **Download trace JSON** for one request and its displayed workflow events (up to 100), or **Download list JSON** for metadata about just the requests matching the current filters. Each file includes a format version and UTC export time. Event details include reported usage and structured inputs and outputs where available. Downloads omit message text, approval arguments and search terms. Files contain identifiers and operational data, so review them before sharing. Download again after a running workflow finishes to capture its final events.
- **System logs** opens the newest prompt. Search by prompt preview, workflow ID or session ID, then select a prompt. Its timeline checks for updates every three seconds. Pause stops polling. Use Refresh in the header to load newly submitted prompts. Expand a row to inspect its JSON. **Download logs JSON** saves only entries matching the active levels, without the prompt preview. Level preferences persist in this browser.
  - **Information** includes successful Flask access records, saved messages, approval decisions and response completion.
  - **Debug** shows individual LangGraph steps, including partial results. These are structured workflow events.
  - **Error** includes failed graph steps and failed Flask Requests linked to the workflow.
  - **Unknown** covers unrecognized outcomes and older request metadata without a captured level.
- **System status** checks nine components on opening and every 30 seconds after the previous check finishes. Choose 15 seconds, 1 minute or Off using Auto-refresh. The header refresh button starts a new check. Leaving the page stops polling.
- Assistant Markdown excludes raw HTML and remote images. Only HTTPS links are clickable. Treat generated text and document excerpts as untrusted content.

## Browser verification

Install the project dependencies above, then install Playwright Chromium and its runtime libraries on the test host.

```sh
(cd web && npx playwright install --with-deps chromium)
RUN_AI_WEB=1 scripts/check-ai-rag.sh
```

Set CHROMIUM_PATH to use an existing compatible executable. The script builds the frontend, starts an isolated storage project, migrates PostgreSQL and launches [the test server](../../tests/web_fixture.py) on a random loopback port. [Playwright](../../web/tests/workspace.spec.ts) uses temporary identities, a real indexed document, the actual probe and approval workflows, and an unconfigured model to test error recovery. It exercises desktop and mobile viewports without sending live model requests. The script removes its storage project and temporary originals on exit.

## Reading a trace

Apply migration 006 before starting the updated API. The Compose API runs migrations on startup. The panel polls every two seconds while open. It shows requests recorded since installation. The feed excludes its own polling requests. Failed storage connections can leave gaps.

For a chat, compare the Flask request ID with the X-Request-ID response header. The HTTP code and duration describe that request. Session and message timestamps come from PostgreSQL. A missing reply is expected while processing or waiting for approval. The workflow status, diagram and event history reflect the latest state of the linked LangGraph thread across retries. Stacked specialist nodes share a parallel stage. Events appear as steps finish. Short runs may complete between refreshes.

## Reading System status

The summary counts passed checks, issues and unverified services. A failure in one dependency leaves the remaining results visible. A missing monitoring response marks the affected checks unknown. Check the timestamp before using a paused dashboard.

- **Application** checks the HTTP response and expected status from /healthz, /livez and /readyz.
- **Storage and indexing** checks PostgreSQL with SELECT 1, the Chroma v2 heartbeat, and a temporary write and read in the document volume. MiniLM verification covers the local archive checksum. The worker reuses the verification result while the file is unchanged. It does not download the model or run inference.
- **AI services** checks permitted MCP tool discovery. Restricted means this account has no visible MCP tools. Discovery alone cannot confirm a particular product lookup. BMF settings are validated automatically. Select Test BMF to send a short stateless inference request. This may use billable capacity. Its result counts for two minutes on the open panel. Automatic checks never send a model prompt.
- **Timing** shows browser round-trip times for application probes, MCP and manual BMF inference. Storage checks report time measured inside Flask. The last checked time uses the browser clock.

## Data Explorer

Connect with an individual account and open **Data Explorer**. The navigator reads PostgreSQL application schemas and the configured ChromaDB default database. Counts show accessible SQL records and linked vector IDs. A lock marks restricted data. New tables and collections appear on refresh and require a reviewed access policy before their records are exposed.

- Select **ai_messages**, search for prompt text and press **Apply**. Choose a row and open **Prompt lifecycle** to inspect its saved session, workflow, LangGraph events, retrieval evidence and API responses. Follow a related record to open a filtered table. The **Relationships** tab separates SQL foreign keys from application links. Checkpoint browsing exposes identifiers and types only.
- Select **ai_documents** and choose **Check integrity** to compare the original file checksum, revision, chunk count, vector IDs and embedding dimensions. Follow the collection link to inspect real vectors, see missing IDs and run **Similarity** using a vector or text. Text search uses local MiniLM. Administrators can inspect raw collection batches for unlinked IDs.
- Use **Structure** for column types, defaults, keys and indexes. Only permitted columns support queries. Search is case-insensitive unless **Exact** is selected. Click column headings to sort. **Charts** summarizes the current page. Scatter plots show the first two embedding components. Use vector similarity for full-dimensional comparisons.
- **CSV** and **JSON** save the current page's visible columns. Files can contain private prompts, replies and document excerpts. **Copy record** includes all permitted fields even when a grid column is hidden.
- The selected table or collection survives reload in the current tab. Refresh manually or select a 15, 30 or 60 second interval. Press Escape to leave fullscreen.

## Agent tokens

Open **Agent tokens** to compare registered roles. The default view shows the last seven UTC calendar days. Use **All time** to include older history. Choose **BMF usage**, **Embedding usage** or **Combined overview**. Combined keeps the two providers separate. One workflow may use both.

- Use the date, agent, model, session, workflow status and usage filters to narrow the report. Use the refresh button or choose 15, 30 or 60 seconds. Automatic refresh starts off. The current tab keeps filters, agent and prompt selection across reloads.
- Select an agent or **Details**. **Overview** compares input, output, daily and hourly usage. **Executions** lists individual records. **Prompts** groups matching records by workflow and shows previews. **Models** breaks down calls by deployment. **Logs** shows event identifiers, outcomes and available input/output snapshots.
- Select a prompt or **View token details** below a chat reply. The analysis shows the entire workflow across all attempts, regardless of dashboard filters. Check the LangGraph path, saved answer and usage by role. Follow links to chat, activity, request trace, logs or Data Explorer. An older request may have left the rolling trace feed.
- **Export CSV** and **Export JSON** download all matching token records across pages. In prompt analysis they cover the entire selected workflow. Downloads exclude prompt and reply text and agent snapshots. They include operational identifiers. Review files before sharing.

### Reading the counts

**BMF** measures reported input and output for individual workflow model calls. Research can call BMF for grounded answers. Tool handles chat inference and model rounds around tools. Planner, API, Reviewer and Response run locally. A local step can run successfully with zero BMF tokens. An agent that never ran has zero steps and no measurement.

**MiniLM** counts non-padding input tokens after truncation. Each indexing batch includes special tokens and overlapping chunks. Retrieval queries can run inside Research. Uploads, document searches, memory operations and text similarity can appear outside workflows. MiniLM runs locally. Its totals have no BMF charge.

**Coverage** compares calls with token metadata against observed calls. Totals include known measurements only. A timeout or missing provider count is unavailable. Historical aggregates and local step markers are excluded from call coverage. A saved chat reply can lack a complete usage total when only some calls reported usage. The prompt analysis retains the available counts.

The report covers retained account data. Deleting a chat or document removes its linked token records. The report excludes stateless inference, operator CLI jobs and provider-internal retries that the application cannot observe. It is unsuitable for billing reconciliation. See the [accounting model](DATA_MODEL.md#agent-token-accounting) and [report API](API_DESIGN.md#agent-token-reports).

### Agent monitoring

The [agent roadmap](AGENT_ROADMAP.md) defines the monitoring checks. Look for the User Agent ID in activity, request traces, token workflow details, System logs and Data Explorer prompt flow. Documents lists explicit project assignments visible to the current user. System status refreshes the size of the system registry and the number of enabled assistants available to this account.

## Connect an approved repository

Set `AI_GIT_TARGETS` on the Flask server to a JSON array. The default empty array denies all connections. Example entry for a trusted administrator-provisioned checkout mounted read-only inside the API container with Git installed and readable by its runtime user

```json
[{"project":"cfw","provider":"local","locator":"cfw-main","root":"/repos/cfw","subjects":["operator","reader"],"refs":["main"],"paths":["src","docs"]}]
```

For GitHub Enterprise or GitLab use `github` or `gitlab`, replace the alias with the exact HTTPS repository URL without .git, omit root and add `"credential":"TEAM"`. Supply a read-only bearer token using a server-side secret exposed as `AI_GIT_TOKEN_TEAM`. Never enter the token in the browser. Use a dedicated deployment override for mounts and secrets. Restart the service after changing the allowlist.

Open Agent Management → System Agents → Git → View details → Repositories. Select an enabled User Agent with Git grants. As an authorized administrator enter a display name, exact target, permitted accounts including yourself, refs and paths from the allowlist. A path grants that file or subtree. Use `*` only for an approved whole repository. Test connection checks the default branch without granting access. Save validates again and records the current profile skills. Edit policy to narrow permissions or refresh the skill snapshot. Review recent revisions in Policy history. Remove the target from deployment to revoke all access. Pull requests require an explicit grant. Git writes default off. See [managed local actions](#managed-local-actions).

### Read from project Chat

Enable the individual Git skills on an editable User Agent first. Save or update the connection to capture those grants and enable the relevant content categories. The built-in General Assistant retains its review-only policy. In a new project conversation send one explicit request per turn. Examples

```text
/git repository_info
/git repository_tree repo="Team project" ref=main path=src limit=10
/git file_read path=docs/guide.md start=2 limit=20
/git remote_list
/git status
```

Choose **View Git result** to recheck permissions and display the data as plain text. Chat stores a request reference and revision. Opening it again requires the same authorized head. If it moved, send a fresh command. Status shows the current worktree and index for a local checkout at the selected head. Remote adapters show the provider host only and do not support working tree status. Local remotes show names only. A request without a unique match needs a repository name or ID. Reads accept regular UTF-8 files up to 256 KiB, 100 lines and 12,000 characters per result. Only deploy trusted checkouts with trusted Git metadata. Path and common secret filters are additional safeguards. Keep secrets outside permitted paths.

### Inspect history

Enable **history** in the repository policy and the individual skills on the profile. Grant branches by short name and tags by full name such as `refs/tags/v1` in both the server allowlist and policy. Start a new chat after editing profile grants.

```text
/git branch_list
/git tag_list
/git commit_history ref=main path=docs/guide.md
/git commit_detail ref=main
/git blame ref=main path=docs/guide.md start=2 limit=10
/git release_analysis base=refs/tags/v1 ref=main
```

The release range excludes commits reachable from the base. Add `commit=<40-character SHA>` for local detail on an ancestor. Local file history follows renames for whole-repository access. History with restricted paths or content categories requires a permitted file path and suppresses summaries and authors. Remote providers return live ref data and commit pages, with metadata-only detail for the resolved head under whole-repository access. Blame and release ranges require an approved local checkout. Shallow local results carry an incomplete-history warning.

### Index a Git snapshot

1. Install the updated Python requirements and apply migrations through 021 before starting Flask. Container deployments need a rebuilt image. Configure the [approved target](#connect-an-approved-repository), MiniLM cache, PostgreSQL and ChromaDB.
2. In **Agent Management → System Agents → Git Agent → View details**, choose an editable project profile. As an assigned administrator grant `git_repository_index`. Save the profile, then save its repository policy with **source** or **configuration** enabled and the narrowest appropriate paths. Saving a policy invalidates existing snapshots for that repository.
3. Open **Indexing**, choose a repository and allowed ref, then click **Index snapshot**. Keep the request open. The panel polls progress during the run. Inspect the commit SHA, completion time, file and symbol totals, verified chunks, measured MiniLM tokens, exclusions and parser versions. A dash indicates no measured token total. **Knowledge** shows the same status without the start control.
4. Run again after a commit. An intact snapshot with matching versions and SHA is reused without embedding. A failure leaves the last successful generation available under its original SHA. Retry after correcting the displayed problem. If a worker exited during indexing, another run reconciles its abandoned job.

The parser supports Python, TypeScript, TSX and C#. Symbols and imports are syntactic observations. Malformed or complex trees and JSON, YAML, TOML, INI, XML, CONFIG and properties files use bounded text chunks. Generated and vendor patterns, binary content, sensitive names and common secret assignments are filtered. Filters cannot detect all secrets. Limit access to safe paths. Each file is limited to 256 KiB. Narrow the policy for snapshots exceeding 10,000 entries, 8 MiB of eligible input, 2,000 chunks or the 120-second processing budget. For incremental refresh see [Synchronize Git sources](#synchronize-git-sources).

### Search indexed Git code

Choose the User Agent that owns the [indexed snapshot](#index-a-git-snapshot). An assigned administrator must enable each desired search skill and save the repository policy with those grants. Saving the policy retires prior snapshots, so index the ref **after** saving. Search readers need the relevant search grant and account assignment. Only the administrator running the index needs the indexing grant.

In a new Chat conversation, send one command per message. Replace the example repository, branch, identifiers and paths with your own values. Use quotes for spaces.

```text
/git code_search repo="Team project" ref=main query="reimburse a customer"
/git code_search query=billing.py limit=2
/git symbol_search query=Ledger.refund path=src/billing.py
/git architecture_analysis query=Ledger
```

Omit `repo` when there is one assigned repository. The default ref is the saved branch. An optional `path` restricts matches to one file. **View Git result** rechecks access and displays up to five plain-text citations with repository, ref, full commit SHA, path and inclusive line range. Long source lines can span several excerpts. Architecture results show observed declarations and imports from source. Resolve runtime dependencies independently. These commands use MiniLM for similarity and do not send repository text to BMF.

A degraded result uses lexical matches when vectors cannot be verified. No supporting code means the search found no evidence within the requested scope. If a ref moved, index its new head and send the command again. Reopening an old result never silently changes its source.

### Compare Git refs

Enable the desired skills on the project User Agent, then save the [repository policy](#connect-an-approved-repository) with both refs, **history** and at least one of **source**, **documentation** or **configuration**. Saving a policy retires prior code indexes. Comparison reads committed blobs directly and needs no index. In a new project chat, replace the example refs with permitted names and send one command at a time.

```text
/git branch_compare base=main ref=topic
/git diff_analysis base=main ref=topic path=src/billing.py
/git conflict_analysis base=main ref=topic
```

Add `repo="Team project"` or the repository ID when several connections are available. **View Git result** rechecks the policy and both SHAs. Rerun the command after either ref moves. Changes describe the **base endpoint → ref endpoint** direction, including differences introduced on the base branch. Expand **Patch** to inspect removed and added lines. The minus and plus ranges give the starting line and count in the old and new files. A zero count marks an insertion or deletion boundary.

- Branch summaries and patches support local, GitHub Enterprise and GitLab connections. Counts cover permitted regular files. Only exact content moves are paired as renames. Edited moves may appear as deletion and addition. Symlinks and submodules are excluded.
- Inspection defaults to 30 changed files, capped at 40. Use `path=` for an exact old or new filename. Line totals, binary counts and definitions cover inspected files only. Binary, sensitive and oversized contents are withheld. Patches show up to 20 complete hunks per file and 12,000 characters across the result. The UI flags omissions. The parser reports up to 12 affected definitions per side for supported source languages.
- Conflict checks require a local checkout. They compare each eligible file with its common ancestor in isolation. **Confirmed text conflict** means Git found conflicting edits in that file. **Uncertain** can indicate unavailable ancestry, a rename, a structural change or omitted content. Even clean text merges can have integration problems. Review the risk and suggested resolution before taking any action. No command applies a patch or runs a repository merge.

### Review a pull or merge request

Grant the desired PR skills and save the GitHub Enterprise or GitLab repository with history, pull requests, the relevant file categories and both branch names. Run `/git pr_list ref=main limit=10` for a live target page. Filtering happens after provider pagination, so a page may be empty. For one request use `/git pr_review number=42 base=main ref=topic`. Substitute `pr_detail`, `pr_summary` or `pr_risk_analysis` with the same arguments. Open **View Git result** for current checks, discussion previews and prioritized findings.

Only same-repository requests with matching live head SHA are supported. Cross-repository grants cannot be inferred from the target. Discussion requires whole-repository access and all file categories. The endpoint comparison may include branch divergence. Private review rules cover added Python literal zero divisors and debugger calls, with filename-based test suggestions. Check the reported coverage and run the appropriate tests independently. Nothing is posted.

### Trace dependencies and release impact

Grant the matching skill and save the repository policy. Index the head with source enabled. Include configuration for npm manifests. Try `/git dependency_analysis path=src/shared.py ref=main` to inspect outgoing references and consumers, or `/git impact_analysis base=main ref=topic` with history enabled to start from changed files. Open the result to inspect changed definitions, file and line chains, candidate tests and unresolved locations.

Estimates cover repository-root and relative Python imports, TypeScript relative imports, unique local npm package names and local `file:` project references. Tests are inferred from consumer paths. Package aliases, dynamic loading, external packages, C# resolution, removed files and unindexed code can leave gaps. An empty list does not establish that a change is safe.

### Synchronize Git sources

1. Apply [migration 022](DATA_MODEL.md#git-source-synchronization). Grant both `git_repository_index` and `git_repository_sync` to the User Agent and save its repository policy with source or configuration access. Saving replaces the policy, retires existing snapshots and clears schedules for that repository.
2. As an assigned agent administrator open **Agent Management → System Agents → Git → View details → Indexing**. Select the User Agent, repository and ref. **Sync now** builds an initial snapshot or checks the published one. **Refresh status** compares the live head to the published SHA and shows last attempt, last success, progress and failures. A missing or unreachable ref shows unavailable. **Cancel sync** takes effect at the next checkpoint before publication.
3. Scheduling is off by default. To opt in, include the administrator's account in `AI_SCHEDULED_SUBJECTS` and restart the API with that configuration. Select the interval and **Enable automatic sync**. The first run is due immediately. **Disable automatic sync** stops future runs. Cancel an active run separately.
4. Use a deployment timer such as cron to invoke `python -m services.ai_agent.run_git_sync` every minute in the API runtime. For Compose, run `docker compose --profile ai exec -T api python -m services.ai_agent.run_git_sync` from the project root. Each invocation processes at most ten due refs. The button saves a schedule in PostgreSQL. It does not install a timer. Check the last attempt and next due time to confirm the worker is running.

The worker rechecks the individual account, scheduling permission, admin role, agent, provider and repository policy. It drops unauthorized schedules. Scheduled failures retry after 5, 10, 20, 40, 80 and 160 minutes, then every 240 minutes until success. A failed sync retains the previous complete snapshot. Chat must still resolve the live, permitted revision. To recover, correct the reported issue and click **Sync now**.

### Approve Git lessons

In Git Agent → Knowledge, record the source review first. Expand **Git lessons**, select a chunk (numbered from one), confirm and propose. This endorses the selected source wording. There is no chat import. The audience is the intersection of the selected assistant and the document readers. Personal uploads stay personal. A reviewer must have both agent administration and approver permission plus source access. Choose a reason and approve or reject. Check failed rules in Review history. Only one version per assistant, audience and topic can be published. A replacement requires the current version. Withdraw a published lesson or roll back to its eligible predecessor. A new document revision requires a new review.

In Chat, enable document retrieval and ask “What are our approved Git lessons on branching?” to restrict the Git lookup to passing lessons. The underlying source remains subject to its ordinary document permissions for all other queries. This workflow changes retrieval and does not train model weights.

### Test Git reads and evaluate components

In **Git Agent → Playground** choose a User Agent with an approved repository, choose a ref and read permission, and pin the live revision. Open the saved configuration test and enter a read command such as `/git file_read path=README.md`. The form appends the repository ID, ref and SHA. View the response, trace, usage and reauthorized evidence. For an existing editable User Agent draft, use the User Agent editor's Playground with the complete command including `repo=<uuid> ref=<name> revision=<sha>`. Both saved and draft grants must allow the read. Stale pins require a new test. There is no follow-up, schedule or publication operation.

**Evaluation → Run evaluation** runs 250 deterministic component cases against the installed code. Review individual inputs, expected facts, citation checks, durations, failure IDs and the comparison with your first run of the suite. Counts measure component behavior on fixed examples. They do not measure model answers, live provider quality, end-to-end release readiness or approval enforcement. No inference is charged by this suite. The Playground uses the ordinary usage ledger.

### Monitor Git operations

Choose a User Agent under Git Agent → Overview. The current inventory shows connections, published files and chunks, latest successful synchronization and accuracy of the latest complete component run for your configuration. Performance covers your workflows started in the last 30 days. One completed, failed or rejected Chat workflow counts once. Success requires completion, a successful final Git attempt and no partial review. Mean elapsed time spans workflow creation through its last update. Attempts include retries. Playground runs and standalone index tokens are separate. No data means the measurement is unavailable.

- **Agent activity** shows the Git skill, attempt, outcome and bounded provider counters. Expand Input & output for the underlying event.
- **Flask Requests** links the request ID to first or later turns, saved messages, graph steps, provider calls and the source index job when used.
- **System logs** filters Information, Debug, Error and Unknown. Download selected entries to correlate timestamps and IDs without exporting the raw prompt or repository contents.
- **Agent tokens → Git details** shows BMF and MiniLM usage. Select **Embedding usage → Executions** for standalone indexing and source search calls. Local zero-token steps are separate from measured calls.
- **System status** checks assigned providers at the default branch and shows the latest sync result and schedule when authorized. The main service summary covers platform checks separately.
- **Documents** shows source indexing results and measured tokens for permitted repositories.
- **Data Explorer** shows index job metadata and up to 20 canonical chunk locations for the latest ready generation per repository with matching Chroma revision keys. It withholds source text, raw embeddings and stale vector locations. Use Refresh Git after permission or ref changes.

## Managed local actions

Keep normal connections read-only. For a dedicated, administrator-controlled local repository, apply migrations through 026 and install Git on the API host. Use a clean, non-bare Git store with plain init configuration, exclusive service ownership, no linked worktrees, no symlinked metadata, no other writers and no concurrent checkout changes. Never mount a developer checkout or share a writable store across projects. The service needs write access to Git metadata. The example only allows creating a review branch.

```json
[{"project":"cfw","provider":"local","locator":"review","root":"/managed/cfw","subjects":["operator"],"refs":["main","agent/review"],"paths":["*"],"writers":["operator"],"writable_refs":["agent/review"],"protected":["main"],"writes":["git_branch_create"]}]
```

1. Configure the target in AI_GIT_TARGETS and the individual writer in AI_AGENT_APPROVERS. Restart Flask. The same authorized human proposes and decides. This is single-person approval.
2. Configure the project User Agent with the required [write skills](git-agent/REQUIREMENTS.md). In Git Agent → Repositories, grant each operation explicitly, enable history and necessary content categories, allow both refs and the entire repository, then save. Only use this mode for users authorized for the whole repository. Local PRs require pull requests enabled.
3. Open **Managed Git actions**, choose the operation, target and applicable source or message. Select **Preview operation**. Inspect the head, payload, risks and any patch as untrusted text. Reject or approve once within five minutes. Dismissing leaves the proposal to expire. Only verified means the expected outcome was observed.
4. Use **Refresh my actions** for recent results and local project reviews. Use the review UUID for comments. A stale proposal requires a new preview. For an uncertain or interrupted action use **Verify without retry**. Stop writes and investigate unresolved outcomes.

Only explicitly allowed, non-default, non-checked-out `agent/` branches can change. Stage replaces your private snapshot with the selected source tree. Commit uses that snapshot. Merge fast-forwards one commit. Revert adds the inverse of the latest single-parent commit. PRs and comments stay in the local PostgreSQL review store. Push publishes one fast-forward commit to an existing branch on a dedicated local mirror. Configure its absolute `mirror` path, display alias `mirror_name` and `mirror_refs` list on the deployment target. Apply the same ownership and configuration requirements to the mirror. No remote writes, force push, reset, branch deletion or automatic follow-up. Chat, Playground and schedules have no write dispatcher.
