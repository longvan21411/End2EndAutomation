# Bounded specialist coordination

## Routing

Preserve [single-specialist selection](../../../services/ai_agent/agents/domains.py) and the [existing probe workflow](../MULTI_AGENT.md). Use a deterministic single read for a simple project fact. Ask for clarification when the target release or scope is ambiguous. Show an explicit plan for multi-domain work. Require user confirmation for the selected plan, purpose, specialists, evidence classes and budget. Edits and external effects require independent native approval outside the read plan.

```mermaid
flowchart TD
    Q[Scoped question] --> P{Needs multiple roles?}
    P -->|No| S[Existing authorized read]
    P -->|Yes| V[Validate DAG, budget and grants]
    V --> U{Confirmed plan?}
    U -->|No| Stop[No dispatch]
    U -->|Yes| R[Resolve approved baseline]
    R --> G[Git history]
    R --> T[Test evidence]
    G --> W[Web analysis if applicable]
    W --> J[Join results and gaps]
    G --> J
    T --> J
    S --> J
    J --> A[Revalidate grants, current pins and claims]
    A --> F[Render supported conclusions and uncertainty]
    V --> X[Cancel or expire]
    X --> J
```

The join waits only for scheduled dependencies or their terminal states. The example asks whether a changed requirement is verified. Run Git and test reads independently after resolving the baseline. Query web behavior only when an authorized changed component warrants it. An unreachable test service leaves the code explanation intact and verification unknown.

## Proposed contracts

- `Plan` carries owner, project, session, workflow, original request, agent configuration, policy and evidence versions, purpose, plan hash, confirmation, deadline, budget and ordered tasks. The server issues all identities.
- `Task` carries parent and task IDs, dependencies, role, skill, typed input pins, allowed action, attempt, cancellation generation, maximum calls, token ceiling and expiry. Pass references and minimal approved context. No bearer credentials or inherited tool lists.
- `Result` carries task ID, status, typed findings, claim-to-pin map, observations, limitations, conflicts, original event, trace and usage IDs. Never accept caller-supplied metrics. Validate returned pins under the caller and receiving service. Distinguish unavailable, denied, partial, timeout, cancelled and complete.
- Proposed initial caps for synthetic trials are one delegation level, five tasks, two concurrent reads, one retry per transient read, 30 seconds total, three model calls and 6,000 aggregate tokens including synthesis. Clamp to stricter native limits. Explicitly count SDK retries or disable hidden retries. Reject oversize plans before dispatch.

## State and recovery

1. Persist a validated plan and dependency order. Reject cycles, duplicate targets, nested dispatch and undeclared operations. Invalidate consent if the plan or grants change.
2. Reserve budget transactionally. Lease each ready task with a generation number and unique operation key. Give concurrent workers separate connections and metering contexts. Checkpoint IDs and digests only.
3. Retry idempotent transient reads with bounded backoff and remaining budget. A worker that loses its lease cannot publish. Reconcile ambiguous provider outcomes before retry. Never replay an external effect blindly.
4. Cancel queued work immediately and signal native jobs. Fence late completions. Preserve actual usage even after cancellation. On timeout deliver only completed, freshly authorized evidence. Reject expired replay. Denied inputs cannot contribute quotes or counts.
5. Merge deterministically by task order and typed pin, preserve dissent and original IDs. Record missing usage as unknown. Reviewer checks each claim against current evidence. If the reviewer cannot validate a claim, remove or downgrade it and state the gap. No model supplies human approval.
