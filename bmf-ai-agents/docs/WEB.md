# BMF Agent web workspace

Open [the workspace](http://127.0.0.1:5000/ai/) after starting Flask or the Compose API. The original JSON home route remains at /. The [React client](../../web/src/main.tsx) uses same-origin requests to the [AI API](API_DESIGN.md). Flask serves the production Vite build. Only the static shell is public.

## Configure access

Use Python 3.12, Node 24 with npm for local builds, and Docker Compose. From the project root, set POSTGRES_PASSWORD and AI_AGENT_USER_TOKENS in the ignored .env as described in [chat setup](CHAT.md). Keep existing settings. Use a distinct random individual token per person. Set AI_AGENT_APPROVERS to the comma-separated subject IDs allowed to decide their own rename requests. An owner without this permission cannot approve or reject a pending change.

Select **Connect** and enter the individual token. The browser keeps it in memory. Disconnect or reload to clear it. Only the theme preference goes to local storage. Keep the upstream BMF key and shared application token out of the web client. Use HTTPS outside loopback. The client requires a modern browser with secure-context Web Crypto.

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

For frontend development, keep the API running at port 5000. Run `npm --prefix web run dev` in another terminal and open [Vite](http://localhost:5173/ai/). The development server proxies only /api/ai-agent to Flask. Rebuild after editing to update the Flask-served version.

## Docker startup

```sh
docker compose --profile ai up -d --build --wait
```

The [Dockerfile](../../Dockerfile) installs locked npm dependencies in a Node build stage and copies the compiled files into the Python runtime. Compose applies migrations on API startup. Add `--profile mcp` alongside `--profile ai` for the optional catalog. Open /ai/ on the configured host port, which defaults to 5000. The first indexing operation may download the MiniLM model into the persistent model cache. See [RAG setup](RAG.md).

## Using the workspace

- **New chat** starts a draft. Sending creates the session. Enter sends, Shift+Enter inserts a line break. Choose automatic routing, a specific source, or chat only. Reopen recent chats from the sidebar. Expand a tool summary for its sanitized result. Citations identify the file and page or lines.
- **Documents** uploads, searches, reindexes and deletes personal files. Repository files are read-only. The paperclip also opens the file picker. After indexing, choose a chat and select My documents to use the library. A file is available to the owner across chats.
- **Agent activity** shows workflows across sessions. Open a row to inspect durations and token counts. The pencil requests a rename through the approval workflow. Verify the proposed title before approving or rejecting. Resume a running workflow after addressing a service error. Refresh to reconcile changes made in another tab. Deleting a chat removes its history and checkpoints.
- **System status** reports configured component states and permitted MCP discovery. Unchecked components have no verified health result. If the connection fails, check the individual token, PostgreSQL credentials and migrations.
- Assistant Markdown excludes raw HTML and remote images. Only HTTPS links are clickable. Treat generated text and document excerpts as untrusted content.

## Browser verification

Install the project dependencies above, then install Playwright Chromium and its runtime libraries on the test host.

```sh
(cd web && npx playwright install --with-deps chromium)
RUN_AI_WEB=1 scripts/check-ai-rag.sh
```

Set CHROMIUM_PATH to use an existing compatible executable. The script builds the frontend, starts an isolated storage project, migrates PostgreSQL and launches [the test server](../../tests/web_fixture.py) on a random loopback port. [Playwright](../../web/tests/workspace.spec.ts) uses temporary identities, a real indexed document, the actual probe and approval workflows, and an unconfigured model to test error recovery. It exercises desktop and mobile viewports without sending live model requests. The script removes its storage project and temporary originals on exit.
