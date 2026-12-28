# BMF Agent web workspace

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
- **Agent activity** shows each message’s first 240 characters and the agents that ran across sessions. Expand a message to compare all registered roles, their latest outcomes and cumulative durations across attempts. Filter by status and expand a row to see the workflow ID, attempt count, agent roles, steps, outcomes, durations and reported token usage. While any listed workflow is running or awaiting approval, the panel checks for changes every five seconds. An expanded workflow stays visible if its status changes. Use Refresh to load new workflows when the list is idle. Open chat takes you to the conversation.
- **Input & output** expands a recorded agent step in Agent activity, chat or Agent Traceability. Agent activity shows the prompt preview for message-driven steps and the saved reply on the completed response step. These come from the chat. The structured log shows routing, retrieval counts, probe checks, tool statuses, approval execution, review decisions or reply statistics depending on the step. Older events and human approval events have no agent snapshots.
- **Approval and recovery** are available in an expanded activity row and in chat. The pencil requests a rename. Verify the proposed title before approving or rejecting. After fixing a service error, choose Resume workflow on the interrupted turn. These actions open the associated chat to show the result. A failed workflow has exhausted its retries and requires a new message. Deleting a chat removes its history and checkpoints.
- **Agent Traceability** shows the latest 200 Flask AI requests for your individual account. Use **Send & trace** to create a new chat and send a real prompt. You can also filter existing requests by prompt preview, ID, route or status. Select a request to pin it or choose **Follow latest chat**. Pause stops automatic refresh. **Open chat** opens the saved conversation.
- **Download logs** saves a JSON snapshot of the loaded data in your browser. In Agent activity, expand a message and choose **Download workflow JSON** for its workflow and ordered events. In Agent Traceability, choose **Download trace JSON** for one request and its displayed workflow events (up to 100), or **Download list JSON** for metadata about just the requests matching the current filters. Each file includes a format version and UTC export time. Event details include reported usage and structured inputs and outputs where available. Downloads omit message text, approval arguments and search terms. Files contain identifiers and operational data, so review them before sharing. Download again after a running workflow finishes to capture its final events.
- **System logs** opens the newest prompt. Search by prompt preview, workflow ID or session ID, then select a prompt. Its timeline checks for updates every three seconds. Pause stops polling. Use Refresh in the header to load newly submitted prompts. Expand a row to inspect its JSON. **Download logs JSON** saves only entries matching the active levels, without the prompt preview. Level preferences persist in this browser.
  - **Information** includes successful Flask access records, saved messages, approval decisions and response completion.
  - **Debug** shows individual LangGraph steps, including partial results. These are structured workflow events.
  - **Error** includes failed graph steps and failed Flask requests linked to the workflow.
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
