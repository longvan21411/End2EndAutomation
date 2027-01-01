# Persistent chat

Phase 07 runs new turns through [durable workflows](WORKFLOWS.md). Phase 04 adds [read-only tool calling](TOOLS.md) to chat. Phase 03 adds owner-scoped PostgreSQL history to the [AI API](API_DESIGN.md). Phase 05 adds [document search](RAG.md). Phase 06 adds [opt-in personal memory](AGENTIC_RAG.md). Only explicitly selected user messages enter the personal indexes. Set use_documents to false for ordinary chat without ChromaDB.

## Run locally

Configure the ignored root .env as described in [storage](STORAGE.md) and [BMF setup](BMF.md). Set POSTGRES_PASSWORD before initializing PostgreSQL. Keep the default host 127.0.0.1 for local Flask or set POSTGRES_HOST=postgres and POSTGRES_PORT=5432 on the Compose network.

Set AI_AGENT_USER_TOKENS to a JSON object mapping stable individual subject IDs to distinct, private random bearer tokens. Generate one per person with `.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(32))'`. For example, replace both placeholders before use.

```dotenv
AI_AGENT_USER_TOKENS='{"alice":"<first-random-token>","bob":"<second-random-token>"}'
```

The subject identifies the owner across token rotations. Never reassign it. Remove a mapping to revoke access and restart all workers after any change. AI_AGENT_TOKEN alone grants no chat access. User tokens also work on status and infer. There is no anonymous fallback. Keep this setup private until the production identity provider, TLS and retention rules are approved.

Run from the repository root. Apply versioned migrations before starting workers and after upgrades. Re-running the migration command skips applied files.

```bash
.venv/bin/python -m pip install -r requirements.txt
docker compose up -d --wait postgres
.venv/bin/python -m services.ai_agent.migrate
.venv/bin/gunicorn --workers 2 --bind 127.0.0.1:5000 app:app
```

In a second terminal, use one user's token. The chat request uses real BMF capacity and may invoke read-only tools.

```bash
read -rs -p 'User token: ' token
base=http://127.0.0.1:5000/api/ai-agent
headers=(-H "Authorization: Bearer $token" -H 'Content-Type: application/json')
sid=$(curl -fsS "${headers[@]}" -d '{"title":"Projects"}' "$base/sessions" |
  .venv/bin/python -c 'import json,sys; print(json.load(sys.stdin)["session_id"])')
curl -fsS "${headers[@]}" -H "Idempotency-Key: $sid-first" \
  -d "{\"session_id\":\"$sid\",\"message\":\"My project is Orion.\"}" "$base/chat"
curl -fsS "${headers[@]}" "$base/sessions/$sid"
```

## Behavior and verification

- POST /sessions accepts a JSON object, including {}. Both list endpoints return items and next_cursor. Follow with ?cursor=... and optional limit (1–100). Session detail returns messages oldest first.
- The model receives up to six recent complete turns totaling at most 16,000 characters plus the current message (up to 8,000 characters). The full history stays in PostgreSQL until DELETE /sessions/{id} purges it and the replay data.
- The service keeps one dedicated database connection per active chat request. PostgreSQL advisory locks reject concurrent turns and deletion with 409. Use direct connections or session pooling. A user message commits before inference. An unanswered message remains visible and excluded from future context. Retry a running workflow before submitting another turn. An exhausted retry budget releases the session.
- Supply a unique Idempotency-Key (up to 128 characters) per turn. For 24 hours, identical retries replay a completed reply or retry an unanswered latest turn. Changed input or retrying an unanswered turn after later messages returns 409. Expired keys can be reused. A retry after an interrupted call may incur additional model usage.
- Run `scripts/check-ai-chat.sh` with Docker for disposable PostgreSQL tests using a simulated model. The script applies migrations twice, starts independent Flask processes, checks restart context, ownership, paging, locking, retries and deletion, then removes its own test resources.
