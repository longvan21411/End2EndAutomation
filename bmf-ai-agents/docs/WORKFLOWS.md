# Durable chat workflows

Phase 07 runs each new chat turn through LangGraph. PostgreSQL stores the workflow and its checkpoints. Ordinary questions use the existing [retriever](AGENTIC_RAG.md) and [read-only tools](TOOLS.md). An explicit rename request pauses for review. The model cannot propose or approve a mutation through its tool list.

## Setup

Use [individual tokens and PostgreSQL](CHAT.md). Add AI_AGENT_APPROVERS to the ignored root .env. Its value is a comma-separated list of configured subject names, for example alice,bob. Leave it empty to deny all decisions. A reviewer must also own the session. Each owner who needs to decide a rename must be on this list. Restart all workers after changes.

For host development, install the updated dependencies and run migrations before starting Flask.

```bash
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m services.ai_agent.migrate
```

For the optional Compose API, rebuild with `docker compose --profile ai up -d --build --wait`. Startup runs the application and LangGraph migrations. The database role needs table and index creation privileges during migration. Use direct connections or session pooling for advisory locks.

## Try an approval without BMF

With USER_TOKEN set to an authorized owner's individual token, run these commands with curl and jq. Use a fresh idempotency key for each new operation.

```bash
base=http://127.0.0.1:5000/api/ai-agent
auth=(-H "Authorization: Bearer $USER_TOKEN" -H 'Content-Type: application/json')
sid=$(curl -fsS "${auth[@]}" "$base/sessions" -d '{}' | jq -r .session_id)
request=$(jq -n --arg sid "$sid" '{session_id:$sid,message:"Rename this chat",
  action:{operation:"rename_session",arguments:{title:"Deployment review"}}}')
pause=$(curl -fsS "${auth[@]}" -H "Idempotency-Key: proposal-$sid" "$base/chat" -d "$request")
echo "$pause" | jq .
wid=$(jq -r .workflow_id <<<"$pause")
decision=$(jq -c '{action_id:.pending_action.action_id}' <<<"$pause")
curl -fsS "${auth[@]}" "$base/workflows/$wid" | jq .
```

The 202 response includes the pending title and action ID. Check both before deciding. You can restart Flask at this point. To refuse the action, use reject in place of approve below.

```bash
curl -fsS "${auth[@]}" -H "Idempotency-Key: decision-$wid" \
  "$base/workflows/$wid/approve" -d "$decision" | jq .
curl -fsS "${auth[@]}" "$base/workflows/$wid/history" | jq .
curl -fsS "${auth[@]}" "$base/sessions/$sid" | jq .title
```

Only rename_session is supported. The action targets the current session. The title must be 1–120 characters. Decisions accept the action_id and an optional comment of up to 500 characters. Arguments cannot be replaced during review. Reject and submit a new proposal to change them.

## Recovery and retention

- Use GET /workflows?status=awaiting_approval or GET /workflows?status=running to find open work. The workflow and history lists accept limit and cursor. A session allows one unfinished workflow. Other turns return 409 until it finishes or the session is deleted.
- Approval releases the paused graph using its original thread ID. A database transaction records both the rename and its execution marker. Retrying after a crash checks that marker. Rejection ends the turn without changing the title.
- Repeat a decision with its original key and body to resume or replay. Conflicting decisions and unkeyed duplicates return 409. Decision keys are scoped by owner and operation until session deletion. Chat keys keep their existing 24-hour lifetime.
- For a running workflow after an interruption, repeat the keyed chat request or POST /workflows/{id}/retry with an empty body. Inference errors include the workflow_id. There are up to three attempts per stage before and after a decision. A failed turn releases its session. A committed rename can still finish recording its response. Read-only calls or inference interrupted before saving a draft may run again and incur model usage.
- DELETE /sessions/{id} also discards pending actions, events and LangGraph checkpoints. Keep PostgreSQL private. Workflow history exposes step metadata without raw checkpoints or prompts. Protect database backups like conversations.

## Verification

See [multi-agent questions](MULTI_AGENT.md) for parallel checks and event usage. Run `scripts/check-ai-chat.sh` for migrations, chat, restart, refusal, authorization, failure injection and checkpoint removal. Run `scripts/check-ai-rag.sh` for document retrieval and memory through the graph. Both use disposable storage and simulated model responses.
