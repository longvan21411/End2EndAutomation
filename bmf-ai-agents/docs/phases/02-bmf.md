# AI Phase 02 — Flask service and BMF integration

Start with notebooks 01 and 02, app.py and the existing service blueprints.

## Implementation

Register services/ai_agent with GET /api/ai-agent/status and POST /api/ai-agent/infer. Centralize BMF settings, Azure and OpenAI-compatible clients, LangChain templates, Pydantic validation, timeouts, bounded retries and redacted errors. Inject clients for offline tests.

## Verification

Test successful inference, invalid input, timeout and missing configuration. Existing services must start without BMF credentials. Keep the live BMF check optional.

See [BMF setup and verification](../BMF.md) for local configuration and the opt-in test.
