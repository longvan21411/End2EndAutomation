# BMF AI assistant architecture

Phase 00 records design decisions for the [implementation plan](IMPLEMENTATION_PLAN.md). The baseline describes the Phase 00 checkout. Phase 01 added [local storage](STORAGE.md). Phase 02 registered the [stateless AI blueprint](BMF.md) with single-identity bearer access. Phase 03 adds [persistent chat](CHAT.md) with per-user credentials. Phase 04 enables [typed local reads](TOOLS.md) through LangChain tool binding. Phase 05 adds [persistent document retrieval](RAG.md) with MiniLM and Chroma HTTP. Phase 06 adds [bounded retrieval and opt-in memory](AGENTIC_RAG.md). Phase 07 runs chat on [PostgreSQL-backed LangGraph threads](WORKFLOWS.md). See the [API contracts](API_DESIGN.md) and [data model](DATA_MODEL.md) for proposed behavior.

## Checkout baseline

- [app.py](../../app.py) registers Newt AI, FinQ and observability. Items live in a process-local list. [Newt AI inference](../../services/newt_ai/routes.py) formats a simulated reply. Keep these contracts intact. No AI Agent blueprint, identity middleware or durable chat store was found.
- [Observability](../../observability/middleware.py) supplies X-Request-ID, access logs and HTTP metrics. The [probe routes](../../observability/__init__.py) return healthy, alive and ready. These responses do not test BMF or database connectivity.
- The [Dockerfile](../../Dockerfile) runs Python 3.12 with two Gunicorn workers, installs root requirements and copies app.py, services and observability. Worker-local memory cannot reliably carry conversations across requests. The original image remains separate from the Compose storage stack.
- [Root dependencies](../../requirements.txt) include the application MCP SDK, PostgreSQL checkpoints and local embeddings. The image packages the Python stdio server. [RAG](../requirements-rag.txt) and [MCP](../requirements-mcp.txt) supply extra notebook dependencies.
- The eight notebooks contain examples and assertions with no saved execution results. No live model, persistence or catalog behavior was established by this review.

## Target boundaries

Keep one Flask application and register a separate services/ai_agent blueprint. This preserves deployment and request tracing while giving chat its own configuration, identity checks and dependency status. The [React and TypeScript client](WEB.md) uses the Flask API. Vite builds the static files served at /ai/.

```mermaid
flowchart LR
    UI[Web client] --> API[Flask AI blueprint]
    API --> Core[Identity and validation]
    Core --> Chat[Chat and LangGraph]
    Core --> Index[Document ingestion]
    Core --> PG[(PostgreSQL)]
    Index --> Files[(Original files)]
    Index --> PG
    Index --> Embed[Local MiniLM]
    Chat --> PG
    Chat --> Model[BMF]
    Chat --> Search[Authorized retrieval]
    Search --> PG
    Search --> Embed
    Embed --> Vectors[(ChromaDB)]
    Chat --> Registry[Tool registry]
    Registry --> Local[Items and probes]
    Registry --> MCP[Python MCP over stdio]
    MCP --> Catalog[ASP.NET catalog]
```

### Notebook migration map

Paths below are proposed under services/ai_agent/. Keep notebooks independent of production startup.

| Reference | Current example | Proposed responsibility | Phase |
| --- | --- | --- | --- |
| [01](../notebooks/01_hello_llm.ipynb) | Chat message and content extraction | core/llm.py and config.py select BMF provider and handle errors | 02 |
| [02](../notebooks/02_langchain.ipynb) | Templates, Pydantic and memory list | core/prompts.py, schemas.py and storage/chat.py validate output and load bounded history | 02, 03 |
| [03](../notebooks/03_tool_agent.ipynb) | Calculator, timezone and Flask test client | tools/registry.py checks permissions and typed arguments, tools/local.py calls shared read services | 04 |
| [04](../notebooks/04_rag.ipynb) | Per-run PDF collection and follow-up rewrite | rag/ingest.py, rag/embeddings.py and rag/retrieve.py manage persistent chunks and citations | 05 |
| [05](../notebooks/05_agentic_rag.ipynb) | Keyword search, decisions and offline replay | rag/decision.py applies evidence checks and search limits across allowed sources | 06 |
| [06](../notebooks/06_langgraph.ipynb) | Conditional routes and in-memory interrupts | workflows/graph.py and workflows/review.py persist checkpoints and enforce approval | 07 |
| [07](../notebooks/07_mcp.ipynb) | Product lookup and arithmetic | mcp/client.py manages sessions and exposes approved tools through the registry | 08 |
| [08](../notebooks/08_multi_agent.ipynb) | Five Python roles and optional live probes | agents/ coordinates those roles plus a dedicated tool role | 09 |

Use __init__.py and routes.py for blueprint wiring. Keep database access and migrations in storage/. Inject clients into services so offline tests can replace network boundaries. Preserve BMF_ENDPOINT, BMF_DEPLOYMENT, BMF_API_KEY and Azure BMF_API_VERSION. Follow the [demo client](../mcp_demo/client.py) provider selection. The Flask Azure adapter adds /api once and leaves /openai to the SDK. Initialize clients on demand with timeouts and bounded retries.

## Chat lifecycle

Phase 07 wraps synchronous chat with a typed graph. Its first approval-gated operation is a session rename submitted explicitly in chat. [Phase 09](MULTI_AGENT.md) adds concurrent probe, retrieval and lookup roles to this graph. Persist a workflow before running it. Resume from a checkpoint in a new request so approval never holds a Gunicorn worker open.

```mermaid
flowchart TD
    A[Authenticate and authorize session] --> B[Persist turn and plan]
    B --> C{Selected work}
    C -->|No tools| R[Review available evidence]
    C -->|Research| D[Search authorized sources]
    D --> E{Evidence sufficient}
    E -->|No and budget remains| D
    E -->|Yes or exhausted| R
    C -->|Probe| F[Check HTTP code and body]
    F --> R
    C -->|Tool| G{Policy permits action}
    G -->|Read allowed| H[Execute registered tool]
    G -->|Approval required| I[Checkpoint awaiting_approval]
    G -->|Denied| R
    I -->|Authorized approval| J[Recheck policy and action ID]
    J --> H
    I -->|Authorized rejection| K[End rejected]
    H --> R
    R --> L[Save answer and citations]
```

Run independent selected branches concurrently. The reviewer waits for each selected branch to finish or time out. Keep separate results and issues, verify citations against current chunks, and report missing evidence explicitly. Default to three retrieval attempts. Treat retrieved text as evidence only. Never let it grant permissions. Checkpoint references and bounded state, including remaining budgets. Rejection ends the workflow without executing the pending action.

## Deployment and remaining risks

- Phase 01 uses loopback ports for host development and Compose service names for containers. Use named volumes for PostgreSQL and ChromaDB, then add persistent originals in Phase 05. Verify Chroma image compatibility with the pinned 1.5.9 client, MiniLM model availability and restoration before relying on persistence.
- Confirm the production identity provider and approver roles before exposing user data. Default to denied access without verified identity. Confirm which document classes may go to BMF and set retention policy before rollout.
- Avoid internal HTTP calls back into a saturated worker pool. Use shared functions for local data and explicit allowlisted targets for live HTTP probes. Distinguish local examples from live results. Item values can differ between workers until the existing item service has shared storage.
- The [MCP server](../mcp_demo/server.py) uses AI_CATALOG_ORIGIN and reserves stdout for protocol messages. The [managed client](MCP.md) limits concurrent children and closes them after each turn. Product prices are integer cents.
- Measure request duration against Gunicorn timeouts. Move long indexing or workflow work to durable jobs if needed, revising the API before introducing asynchronous responses. Test Prometheus aggregation across workers. Keep prompts, documents and user identifiers out of metric labels.
