# Proposed architecture

[Inventory](AUDIT.md) distinguishes existing modules from proposed work. The internal role `website_crawl` owns acquisition and lifecycle operations. Research remains the retrieval path. Source management requires explicit authenticated UI actions or a previously authorized schedule. The role has no chat-triggered network operations.

## Components

```mermaid
flowchart LR
  UI[System Agent source panel] --> API[Flask routes and schemas]
  API --> KB[website_crawl service]
  KB --> SQL[(PostgreSQL)]
  KB --> Jobs[Durable job worker]
  Jobs --> Policy[Policy and connector checks]
  Policy --> Fetch[Public HTTPS worker or scoped connector]
  Fetch --> Ingest[Existing document ingestion]
  Ingest --> SQL
  Ingest --> Files[(Originals volume)]
  Ingest --> V[(ChromaDB)]
  Research[Research Agent] --> SQL
  Research --> V
```

## Knowledge ingestion

```mermaid
sequenceDiagram
  actor Owner
  participant UI
  participant KB as website_crawl
  participant Reader as Approved reader
  participant Store as Document pipeline
  Owner->>UI: Enter URL and request preview
  UI->>KB: Save URL and preview saved revision
  KB->>Reader: Check policy and read
  Reader-->>KB: Bounded content
  KB-->>UI: Sanitized excerpt and expiring preview ID
  Owner->>UI: Confirm import
  UI->>KB: Source revision and preview ID
  KB-->>UI: From Phase 10 return job ID after enqueue
  KB->>Reader: Reauthorize and fetch again at execution
  alt Expired or changed
    KB-->>UI: Require new preview
  else Matches preview
    KB->>Store: Extract, chunk, embed and index
    Store-->>KB: Ready document and revision or failure
    KB-->>UI: Status and safe history
  end
```

Phase 07 uses the existing synchronous confirmation path. Phase 10 queues work with the same validation at execution. Preserve the original expiry and one-preview rule. Never extend approval because of queue delay. Crawl approval separately binds the root, scope, limits and source version.

## Retrieval

```mermaid
flowchart TD
  Q[User Agent question] --> R[Research knowledge skill]
  R --> P[Resolve owner, configuration and eligible pins]
  P --> V[Search authorized vectors]
  V --> C{Current evidence and access?}
  C -->|Yes| A[Grounded response with source URL and revision]
  C -->|No| N[Exclude result or report insufficient evidence]
```

Recheck eligibility before output. Keep pre-existing account and project review boundaries. A source assignment alone grants no publisher access.

## Synchronization

```mermaid
flowchart TD
  M[Manual refresh] --> L[Check lock, owner, revision and policy]
  S[External scheduler] --> D[Due document check]
  D --> L
  L --> F[Read through approved connector]
  F --> O{Outcome}
  O -->|Unchanged| T[Record check time]
  O -->|Changed| U{Replacement authorized?}
  U -->|Yes| I[Index revision and require renewed pins]
  U -->|No| P[Show pending change]
  O -->|Access withdrawn| W[Block retrieval and apply withdrawal policy]
  O -->|Transient error| B[Bounded retry and stale indicator]
```

Use one scheduling authority per managed document. Respect existing checks for documents outside this feature. Retain a manual path if scheduling is disabled.

## Permissions

```mermaid
flowchart TD
  Request --> Auth{Individual account?}
  Auth -->|No| Deny
  Auth -->|Yes| Own{Owner and current access?}
  Own -->|No| Deny
  Own -->|Yes| Mode{Operation}
  Mode -->|Manage| Policy[Validate source policy and action]
  Mode -->|Assign| Admin[Require admin and eligible profile]
  Mode -->|Read| Pins[Check access path, admin for assigned pins, revision and review]
  Policy --> Gate{All checks still valid?}
  Admin --> Gate
  Pins --> Gate
  Gate -->|No| Deny
  Gate -->|Yes| Allow
```

See [security](SECURITY.md), [API](API_DESIGN.md) and [data model](DATA_MODEL.md) for failure behavior.

## System role and authority

Reserve `website_crawl` in SYSTEM with explicit NAME, module description, VERSION, DEPENDENCIES and empty SKILLS. Keep operation descriptions in management metadata outside the grantable skill catalog. Introduce a small explicit management-only role set. Require the disjoint union of that set and workflow step roles to equal SYSTEM and require every management-only role to have zero grants. Keep the existing workflow graph unchanged. Report source jobs separately from model turns, token usage and workflow execution counts.

Source ownership belongs to the authenticated individual. Expose owner controls to eligible individuals even when profile editing is disabled. Restrict assignment and use of assigned collection pins to the existing admin path. A User Agent operates in the caller's permission context. Other accounts need independent rights. Providing shared cross-account access would require a separate authorization design.

## Rollout boundary

Keep new writes and acquisition independently switchable. Use the same service from the existing UI and the new panel where semantics agree. A shared preview component may select a different endpoint, but a token must never cross purposes. From the first managed import, enforce source eligibility in all existing document readers. Phase 11 adds presentation and verification of grounded answers. Phase 16 adds scheduling preferences after safe coexistence with legacy checks has been demonstrated.
