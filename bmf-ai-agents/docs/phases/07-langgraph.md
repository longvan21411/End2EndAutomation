# AI Phase 07 — LangGraph workflows and approval

Start with notebook 06 and the chat, retrieval and tool interfaces.

## Implementation

Define typed state for identity, context, plan, evidence, results, budgets, review and response. Route planning, retrieval, tools, review, approval and response conditionally. Use PostgreSQL checkpoints, bounded retries and idempotent execution. Expose workflow details, history, approval and rejection under /api/ai-agent/workflows/{id}. Authorize access and decisions.

## Verification

Test both review branches, unauthorized decisions, failure recovery and retries. Pause, restart and resume the same thread. Check completed side effects execute only once.
