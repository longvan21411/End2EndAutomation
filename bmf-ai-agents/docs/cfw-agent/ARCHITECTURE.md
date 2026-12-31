# Architecture and service contracts

## Decision

Keep `cfw` as a User Agent. System Agents supply individual capabilities. Build reusable project services behind explicit opt-in policy. A second CFW identity would split chat history and create another permission model. Do not fork the [registry](../../../services/ai_agent/agents/registry.py), copy specialist databases or give an LLM a generic tool executor.

The diagrams combine current components with proposed project services. The project policy, evidence resolver, coordinator and claim review extensions are new work. Scope staged releases by capability.

```mermaid
flowchart TD
    UI[Chat and Agent Management] --> API[Flask owned routes]
    API --> Scope[Current actor and project policy]
    Scope --> Session[Versioned session]
    Session --> Graph[Existing LangGraph workflow]
    Graph --> Single[Current single specialist or research]
    Graph --> Plan[Opt-in project coordinator]
    Plan --> Read[Authorized read adapters]
    Read --> Git[Git and web services]
    Read --> Req[Requirement and test services]
    Read --> Design[UI evidence and build records]
    Single --> Evidence[Evidence resolver]
    Read --> Evidence
    Evidence --> PG[(PostgreSQL authority)]
    Evidence --> Vector[(Chroma candidates)]
    Evidence --> Review[Claim review and response]
    Review --> UI
    Graph --> Audit[Workflow events and original usage]
    Plan --> Audit
```

## Existing boundaries

[Flask](../../../services/ai_agent/routes.py) resolves an individual principal in `owned`. `session_agent` compares current grants and configuration with the session. `advance` restricts document candidates, delegates retrieval and runs the graph. [Graph construction](../../../services/ai_agent/workflows/graph.py) uses LangGraph and PostgresSaver. It already distinguishes tools, planning, research, review, approval and response. [BMF](../BMF.md) supports deployment-specific and compatible endpoints. The stateless inference route has no project session and must never serve as a shortcut into protected retrieval.

## Proposed data flow

```mermaid
sequenceDiagram
    participant U as Project user
    participant A as Flask
    participant G as Graph
    participant S as Scoped sources
    participant M as BMF
    U->>A: Session and question
    A->>A: Resolve actor, agent, versions and policy
    A->>G: Intent and permitted operations
    G->>S: Search current authorized revisions
    S-->>G: Pins, locators and gaps
    alt Sufficient approved material
        G->>M: Minimum approved excerpts when allowed
        M-->>G: Candidate claims with local reference IDs
        G->>S: Validate references and current authorization
        G-->>A: Verified claims and separate advice
    else Missing or restricted
        G-->>A: Insufficient evidence or local safe result
    end
    A->>A: Recheck visibility and record outcome
    A-->>U: Answer, citations, gaps and request ID
```

## API contract

Existing paths relative to `/api/ai-agent` include `POST /sessions` with `agent_id`, `POST /chat` with `session_id` and `message`, `GET /agents/management`, `GET /workflows/{id}/history` and `POST /tokens/report`. Preserve their schemas. Use optional, versioned response extensions or separate workspace reads. New project operations in the guides are **proposals** relative to `/api/ai-agent/agents/{identifier}/expert`. Existing paths are marked explicitly. Adapters call underlying Python services under the original principal. Do not call internal HTTP with elevated credentials.

- Use strict request models, reject extra fields, enforce the content type and a bounded body. Bind the project to the path and owner to the principal. Require `configuration_version` for proposed calls, plus any selected profile revision, immutable inputs and session or workflow ID when applicable. Reject cross-bound session IDs.
- Return `schema_version`, `request_id`, `state`, `as_of`, `items` or typed result, `evidence`, `gaps` and optional opaque `next_cursor`. Include original workflow and event IDs for work done. Bind cursors to scope, filters and versions. Default to 25 items and cap at 100. Use private no-store responses.
- Proposed states include complete, partial, insufficient, stale, denied, unavailable, cancelled and timed_out. Use 200 for an authorized completed read including explicit gaps, 201 for creation, 202 for accepted background work, 400 for invalid requests, 401 for missing credentials, 403 for forbidden operations, opaque 404 for inaccessible resources, 409 for stale pins or changed retries, 429 for limits, 503 for unavailable services and 504 for elapsed deadlines with no deliverable result.
- Every mutation or chargeable submission requires `Idempotency-Key` and a typed intent. Bind approval to operation, digest, actor, scope, versions and expiry. Use optimistic concurrency for edits. A browser click cannot override a server grant. Recheck at publication, retry and download.
- BMF invocation uses [the existing client](../../../services/ai_agent/core/llm.py) and [meter](../../../services/ai_agent/storage/meter.py). Enforce outbound policy before any excerpt leaves. Reserve retry allowance across SDK and graph attempts. Keep raw Git contents, screenshots, private imports and tool output out of generic synthesis. Use safe derivative facts or render locally. Missing BMF must leave deterministic authorized reads usable.

See [storage](DATA_MODEL.md), [delegation](MULTI_AGENT.md) and [security](SECURITY.md) for the rest of every phase contract.
