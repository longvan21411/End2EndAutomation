# Official documentation in React/Node.js reviews

Phase 03 adds an administrator import API and version-aware retrieval to `react_express/web_review`. Import is explicit. No upstream documents ship with the application. The management dashboard for imports belongs to Phase 14.

## Prepare and approve a section

1. Apply [migration 027](../../../services/ai_agent/storage/migrations/027_official_sources.sql) with the existing migration command. Configure PostgreSQL, ChromaDB, MiniLM, original file storage and an individual identity in `AI_AGENT_ADMINS`. See [document operations](../RAG.md).
2. Review a Markdown or MDX file from the permitted source tree at an immutable commit. Verify the commit belongs to the intended upstream release, check the material's reuse terms and determine its compatibility. The operator is responsible for those judgments. The server verifies the approved bytes and repository path. It does not infer licensing or release membership.
3. Select an exact, unique Markdown heading without its initial hash marks. The importer takes that heading and nested sections up to the next heading of equal or higher rank. It ignores heading markers in fenced code. It does not render MDX or execute examples.
4. Send the fields below as JSON to `POST /api/ai-agent/documents/official` using the administrator's individual credential. The server builds a fixed HTTPS URL on raw.githubusercontent.com, disables redirects and environment proxies, bounds the download to 2,000,000 bytes and verifies the whole file SHA-256 before extraction. No custom URL or provider token is accepted.

| Field | Value |
|---|---|
| publisher | One of the identifiers below |
| commit | Full 40-character lowercase Git commit ID |
| path | Repository-relative path ending in .md or .mdx under the specified subtree |
| section | Exact heading text, including any trailing anchor markup |
| version | Approved numeric compatibility prefix with one to three components, such as `18` or `18.2`. For an unversioned reference use a reviewed numeric snapshot identifier |
| file_sha256 | Lowercase SHA-256 of the original file bytes. In a trusted checkout use `git show "$commit:$path" \| sha256sum` |
| rights | Reviewed reuse basis and any attribution required |
| approved | JSON boolean `true` confirming the review |

| Publisher | Upstream repository | Permitted subtree |
|---|---|---|
| react | reactjs/react.dev | src/content/ |
| node | nodejs/node | doc/api/ |
| express | expressjs/expressjs.com | en/ |
| typescript | microsoft/TypeScript-Website | packages/documentation/ |
| mdn | mdn/content | files/en-us/ |
| vite | vitejs/vite | docs/ |
| playwright | microsoft/playwright | docs/src/ |
| vitest | vitest-dev/vitest | docs/ |

The [source policy](../../../services/ai_agent/rag/official.py) is maintained in source control. Supported paths use ASCII letters, digits, spaces, hyphens, underscores, dots and forward slashes. A rejected digest, heading, redirect or invalid request returns 400. Access denial returns 403. A publication conflict returns 409. Dependency failures return 503.

## Use and verify

The response includes the document ID, revision, status, chunk count, measured embedding tokens, preview and `official` metadata. Open `GET /api/ai-agent/documents/{id}` for detail. An identical import returns `duplicate=true` with the saved counts and no new embeddings. Identical section bytes under different provenance return a conflict under the existing owner-level unique content rule.

The importing account owns the document. General Assistant can use its owner's approved sections. A project requires an assigned document ID, knowledge access, the `web_review` grant and the same document ACL. Assignment never shares a private upload with another account. Start a fresh session after changing a project profile. Choose knowledge retrieval in Chat or send `use_documents=true` and `source=knowledge` in the chat API. Explicitly disabling documents bypasses retrieval.

Ask “How does React 18.2 rendering work?” The most specific compatible approved prefix wins. An approved 18 section covers 18.2, while a section approved only for 18.2 cannot establish all of 18. If no version is specified, a single authorized documentation version supplies the target. Ambiguity or an unavailable requested version produces a local notice without BMF. This is a documentation match. Use the [Phase 04 profile](PROJECT_PROFILES.md) to inspect declared and locked versions, then specify the intended version in Chat.

The specialist searches only compatible revision keys for the selected publisher. Queries without a matching official target retain ordinary retrieval. Generic search and Git review exclude these official sections. Every grounded citation carries a document ID, revision, chunk, section-relative line range and `official` metadata with publisher, version, section and pinned URL. Check `ai_official_sources` in Data Explorer for source history and `ai_documents.revision` for the active pointer. Data Explorer applies its existing administrator and owner rules.

## Retire or recover

- To withdraw an active source, the owning administrator posts `{"revision":1}` with the actual active revision to `/api/ai-agent/documents/{id}/retire`. A stale revision returns 409. Retirement excludes the publication from new retrieval and citation validation. Historical messages stay saved. Use document deletion for removal of stored material.
- An updated section at the same path, heading and version stages a new revision. A failed replacement keeps the previously published revision available unless retired. Reindexing a retired revision is blocked. A new approval with changed content or a new version is required.
- Run `.venv/bin/python -m services.ai_agent.reconcile_documents` with the deployment storage configuration to clean abandoned vectors and originals. See [recovery](../RAG.md#limits-recovery-and-verification). Recheck the active pointer before retrying publication. Reindexing from the stored section preserves the original retrieval time.
