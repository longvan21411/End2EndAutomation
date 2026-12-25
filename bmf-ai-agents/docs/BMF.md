# Stateless BMF inference

Phase 02 adds [two Flask routes](../../services/ai_agent/routes.py). They require neither PostgreSQL nor ChromaDB. Each prompt is independent. No message history is stored.

## Local setup

Use the existing Python 3.12 environment with root requirements installed. Copy the relevant settings from [.env.example](../../.env.example) into the ignored root .env without replacing existing entries. Process environment values take precedence. Restart workers after changes.

- AI_AGENT_TOKEN authenticates incoming requests for a single application identity. Use an independent random value. Without this token or [individual credentials](CHAT.md) both routes return 503. With it configured, a missing or incorrect bearer token returns 401. Keep this token separate from the BMF key. Do not distribute it to browser clients or use it as a per-user identity.
- BMF_ENDPOINT, BMF_API_KEY and BMF_DEPLOYMENT configure outbound calls. Supply a trusted HTTPS endpoint without embedded credentials, query or fragment.
- For OpenAI-compatible chat, supply the full URL ending in /chat/completions. For the Azure BMF gateway, supply the gateway root and BMF_API_VERSION. The adapter adds /api and the SDK adds /openai/deployments/{deployment}/chat/completions. Verify this path with your gateway before rollout.
- BMF_TEMPERATURE defaults to 0 (range 0–2). BMF_TIMEOUT_SECONDS defaults to 10 per attempt (positive, up to 120). BMF_MAX_RETRIES defaults to 1 (0–3). Allow for retries and backoff when setting server timeouts.

For a temporary local token, run the following in a Bash terminal. Run the client commands from the same shell after starting Gunicorn. The second curl command sends one real BMF prompt and can incur usage.

```bash
export AI_AGENT_TOKEN="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(32))')"
.venv/bin/gunicorn --bind 127.0.0.1:5000 app:app &
server_pid=$!
base=http://127.0.0.1:5000/api/ai-agent
curl -sS -H "Authorization: Bearer $AI_AGENT_TOKEN" "$base/status"
curl -sS -H "Authorization: Bearer $AI_AGENT_TOKEN" -H 'Content-Type: application/json' \
  -d '{"prompt":"What is an HTTP status code?"}' "$base/infer"
kill "$server_pid"
```

Wait for Gunicorn to start before running curl. Keep the server on loopback for local development. Use TLS and the approved identity mechanism before sharing it.

## Behavior and checks

GET /status validates settings without network calls. A configured BMF component is unchecked until used. No last-known health is cached. Other components remain unchecked in this phase.

POST /infer accepts a single nonblank prompt up to 8,000 characters after trimming. The model field is the configured deployment. The optional token counts are returned as usage or null. For example, a successful response could be:

```json
{"answer":"An HTTP status code reports the outcome of a request.","model":"demo","usage":null}
```

See [error format](API_DESIGN.md#errors). Use X-Request-ID to correlate failures. A configuration error returns 503, a malformed upstream answer returns 502 and a timeout returns 504.

Run `.venv/bin/python -m unittest tests.test_ai_agent` for offline checks. The SDK tests intercept HTTP and check both request paths. To send one real request with your configured credentials, run `RUN_LIVE_BMF=1 .venv/bin/python -m unittest tests.test_ai_agent.LiveBMFTest`. The live check is disabled by default.
