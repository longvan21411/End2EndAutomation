# AI Phase 03 — Chat and persistent history

Start with notebook 02 and the Phase 00 identity and API contracts.

## Implementation

Add PostgreSQL migrations for owned sessions, messages, timestamps, model usage, citations and tool references. Under /api/ai-agent expose POST and GET /sessions, GET and DELETE /sessions/{id} and POST /chat. Bound the context window. Enforce ownership using authenticated identity. Keep any local identity mode explicitly development-only.

## Verification

Save a project name, restart the app and verify a follow-up receives that context. Test deletion and denial of cross-user reads, writes and deletion. Verify history across workers.

See [setup and verification](../CHAT.md) and the [integration checks](../../../scripts/check-ai-chat.sh).
