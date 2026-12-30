# Review an interface with approved design guidance

## Enable a project

1. Before starting this backend version, apply [migration 032](../../../services/ai_agent/storage/migrations/032_design_guidance.sql) with `.venv/bin/python -m services.ai_agent.migrate` against the intended environment. The existing PostgreSQL, original document storage, ChromaDB and MiniLM settings apply.
2. In Agent Management, edit an enabled User Agent that you are authorized to configure. Grant UI/UX → `ui_review` for text review. Grant `ui_knowledge_search` and Research → `knowledge` for approved design retrieval. Save the profile. No default profile gains either skill. The system role is internal.
3. As an authorized agent administrator, import a reviewed section below. Assign its returned document ID to the profile through the existing knowledge configuration. Save and start a new conversation. Configuration changes preserve old history.
4. Select the User Agent in Chat and ask “UI/UX review of keyboard focus on the checkout form”. Supply the behavior you observed. For guidance, enable document use. Review with documents disabled requires the existing chat grant. A project limited to retrieval requires evidence.
5. Check Flask requests and Agent tokens for the workflow and existing usage records. UI/UX advice has no browser, image inspection or repository effects. See [explicit inspection operations](INSPECTION.md) for separate Git, browser and media permissions. The dashboard remains planned.

## Import a section

Send authenticated JSON to `POST /api/ai-agent/agents/{identifier}/ui-ux/knowledge`. The identifier selects an accessible, enabled User Agent. The server derives project identity. Only an individual administrator with access to that agent can publish. Source URLs are citation references. The application never downloads these pages or asserts that a supplied excerpt matches a remote website. The administrator verifies provenance, classification and reuse rights before submitting content. No third-party material is bundled.

| Field | Value |
|---|---|
| `namespace` | `global` for approved guidance reusable across assigned projects in this account, or `project` for this User Agent only. Neither scope shares an owner's documents with another account. |
| `authority` | For global use one of `wcag`, `apg`, `mdn`, `heuristics`, `responsive`, `inclusive`, `material`, `apple`, `fluent`, `carbon`. For project use `project`. See [allowed hosts](../../../services/ai_agent/rag/design.py). |
| `url`, `version`, `language` | HTTPS source with an explicit section fragment, publisher revision and language tag such as `en`. WCAG accepts 2.2 under `www.w3.org/TR/WCAG22/`. APG uses `www.w3.org/WAI/ARIA/apg/`. Use stable paths without query strings or credentials. |
| `markdown`, `sha256` | One ATX heading followed by nonempty text, at most 50,000 characters. Use LF and compute the lowercase SHA-256 of the trimmed UTF-8 section. Submit other headings separately. Overlapping chunks retain the heading, URL, anchor and line range. |
| `rights`, `approved`, `valid_days` | Record license or permission basis, explicit boolean true and a validity period from 1 through 365 days. |
| `normative` | Defaults to false. Set true only for an operator-verified normative WCAG section. Project preferences and other conventions cannot override standards. |
| `rule`, `value` | Use a common lowercase semantic rule key and a normalized value for comparable guidance. For example use `navigation.focus` and `visible`. Different values under one rule cause a conflict notice before inference. |

The document key binds namespace, project, language and anchored URL. A changed heading at the same anchor creates a revision. Changing the anchor creates a new document requiring assignment and retirement of the previous one. Matching approved imports reuse the existing revision. Identical content under another identity conflicts under the existing owner-wide deduplication policy. A renewed approval can refresh an expired unchanged section.

## Search and lifecycle

Use `POST /api/ai-agent/agents/{identifier}/ui-ux/knowledge/search` with an individual credential and both retrieval grants.

```json
{"query":"keyboard focus","namespace":"both","top_k":5}
```

Choose `global`, `project` or `both` (default). The response contains `matches`, `notice` and `evidence`. Each match includes its excerpt, distance, document ID, revision, chunk, source and official citation. The search endpoint does not invoke BMF. In design-enabled UI/UX Chat the knowledge lookup uses both namespaces. Explicit WCAG queries require approved WCAG evidence. Generic document search excludes these publications. Text is untrusted and cannot authorize tools.

The server filters active permitted revision keys before similarity search and rechecks returned citations. An expired or stale assigned section or conflicting rule blocks the selected scope until corrected. This conservative comparison uses administrator-supplied rule keys and values. It cannot detect arbitrary contradictions in prose. Missing evidence and unsupported citations produce qualified responses.

Inspect `GET /api/ai-agent/documents/{id}` for status, active revision, provenance, retrieval time and preview. A failed replacement retains the previous published revision if still valid. Reindex via `POST /api/ai-agent/documents/{id}/reindex` to rebuild embeddings without extending approval. For retirement an administrator sends `{"revision":1}` with the actual active revision to `POST /api/ai-agent/documents/{id}/retire`. Delete through `DELETE /api/ai-agent/documents/{id}`. Pending cleanup uses `.venv/bin/python -m services.ai_agent.reconcile_documents`. Historical messages remain subject to the existing retention policy.

For rollback, revoke the new grants and retire publications before returning to older code. Preserve the additive column and pinned role definitions for historical profiles. Restore a consistent database and artifact backup if a full downgrade is required.

## Reviewed project decisions

POST to `/api/ai-agent/agents/{project}/ui-ux/inspections/{run}/lessons` with proposal_id, digest and action. Requires current inspection access, the proposal skill and ui_design_handoff. Use history to inspect decisions. For suggest, supply explicit boolean consent, a selected finding fingerprint, kind (rule, preference or exception), guidance, rationale and optional hours. Only approved designs can supply evidence. Approvers use approve or reject with lesson_id and confirm any prior conflicting lesson with supersedes. Authors can withdraw or delete. Expiry is capped by the source job (normally 24 hours). No model training occurs.

Inspection artifact reads include design_lessons outside the immutable artifact. Citations match owner, project, repository, ref, SHA, scope and scenario. Exceptions are advisory and never override failed checks. Changing the pin or revoking access removes applicability. Migration 039 uses a transactional partial PostgreSQL index to avoid stale vector copies. Operators can rebuild with `REINDEX INDEX ai_ui_published`. Removing the source cascades through its derived records.
