# Project knowledge lifecycle

The [existing pilot](../AGENT_KNOWLEDGE.md#cfw-pilot-with-current-features) starts with assigned documents. The first useful milestone is a small reviewed set answering real maintainer questions. Indexing does not train a model. An empty CFW profile should explain the evidence gap.

| Source group | Required authority and locator |
|---|---|
| Overview, goals, glossary, architecture and decisions | Maintainer-approved edition, heading and component ID |
| Business, system and software requirements | Exact Requirement revision, approval and baseline membership |
| API, data schema, design and source | Specification operation or section, repository, commit, path and lines |
| Build, deployment, tests, incidents and releases | Approved run, artifact digest, environment, observed time and expiry |
| Troubleshooting and lessons | Reviewed source pins, owner, applicability, review date and withdrawal path |

For every version record project, visibility, owner, approver, audience, classification, category, native ID and locator, revision, digest, effective dates, supersession, parser and embedding versions, gaps and related pins. Avoid credentials, private URLs and raw logs.

```mermaid
flowchart LR
    S[Authorized source] --> V[Validate and stage]
    V --> D[Digest and duplicate check]
    D --> P[Review and publish revision]
    P --> DB[(PostgreSQL metadata)]
    P --> I[(Scoped vector index)]
    Q[Question] --> A[Actor, project and version filter]
    DB --> A
    A --> L[Lexical lookup]
    A --> R[Semantic lookup]
    I --> R
    R --> F[Merge by pin and rank]
    L --> F
    F --> C[Recheck grants and locators]
    C --> H[Cited facts or gaps]
    P --> X[Retire or withdraw]
    X --> A
```

## Retrieval contract

- Reuse [ingestion](../../../services/ai_agent/rag/ingest.py), [embeddings](../../../services/ai_agent/rag/embeddings.py) and [retrieval](../../../services/ai_agent/rag/retrieve.py). Personal knowledge needs assignment and ownership. Repository documents need assignment and repository permission. Separately check official guidance, design namespaces and Git access.
- Use the parser supported by the source owner. The private Requirement import formats do not automatically become general chat formats. Parse untrusted inputs under existing size, time and type constraints. Quarantine invalid or partially read inputs.
- Add a scoped lexical branch for IDs and exact terms. Expand only approved aliases. Combine authorized results using reciprocal rank with stable pin tie-breaking. Deduplicate by revision and locator. Evaluate ranking against the current semantic path before enabling it.
- Scope candidates before ranking. Re-read cited chunks and hashes from the owning service after ranking, before the model and at delivery. A stale index triggers a labeled authorized lexical fallback or insufficient evidence. Never broaden to unassigned material.
- Authority depends on question type. Approved requirements describe intended behavior, source describes implementation, matching runs describe observed behavior. Keep contradictory claims separate. Unreviewed lessons cannot override an approved source.
- Return gaps by category without revealing hidden records. A rejected answer can propose a missing source for a maintainer. Use explicit review for ingestion, promotion, replacement and removal. Never ingest the conversation automatically.
