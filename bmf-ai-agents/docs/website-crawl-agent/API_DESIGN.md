# Proposed API contract

Use the existing Flask blueprint at `/api/ai-agent`. Existing Research endpoints include POST `/research/urls/{preview,import,discover}`, PUT `/research/sync/<did>` and GET/POST `/research/collections`. Preserve their clients. Delegate to shared services without internal HTTP loops.

The Website Crawl Agent uses `/website-crawl`. Existing `/kb-url` links resolve to the same handlers with identical authentication and ownership checks. New job receipts link to the canonical path.

## New routes relative to the blueprint

| Method and path | Contract | Phase |
|---|---|---|
| POST /website-crawl/sources | Validate JSON below, return 201 with id, revision 1 and saved state. No network. | 04 |
| GET /website-crawl/sources | Owner-only cursor page with items and next_cursor. Default 20, maximum 100. | 04 |
| GET /website-crawl/sources/{id} | Safe settings, revision, permissions, page status and last check. | 04 |
| PATCH /website-crawl/sources/{id} | Require expected_revision and changed fields. Increment revision and invalidate preview. | 04 |
| DELETE /website-crawl/sources/{id} | Require If-Match revision. Archive and return 200 with retention summary. | 04 |
| POST /website-crawl/sources/{id}/preview | expected_revision. Return preview_id, expiry, excerpt, bytes, chunk_count and duplicate decision. | 07 |
| POST /website-crawl/sources/{id}/import | expected_revision and preview_id. Return document reference on synchronous success. From 10 return 202 and job_id. | 07, 10 |
| POST /website-crawl/sources/{id}/refresh | Manual preview of current source. Confirm through import. | 07 |
| GET /website-crawl/sources/{id}/knowledge | Owner-only cursor page of up to 10 visible saved revisions, newest first. Each includes the URL, revision, chunk count, update time and up to five distinct headings or excerpt lines from the first 12 stored chunks. Previews are excluded. | 09 |
| GET /website-crawl/sources/{id}/jobs | Cursor history with safe outcomes. | 10 |
| GET /website-crawl/jobs/{job_id} | State, stage, completed and total if known, attempts, error_code, timestamps and result references. | 10 |
| POST /website-crawl/jobs/{job_id}/cancel | Cooperatively cancel pending work. Return current state if already terminal. | 10 |
| PUT /website-crawl/sources/{id}/schedule | expected_revision, enabled, interval_minutes and auto_update. Report effective policy and next check. | 16 |

Example create body with an illustrative address supplied by the user

```json
{
  "name": "Project manual",
  "url": "https://docs.example.org/manual/start",
  "provider": "url",
  "mode": "single"
}
```

The URL travels in JSON. Never accept owner IDs, tokens, authorization headers for publishers or network overrides in the body. Derive account from existing authentication. Reject unknown fields and disabled modes. Phase 13 adds mode `crawl` with max_depth and max_pages. Phase 14 enables `confluence` and `sharepoint` through configured connectors. Use the existing collection editor and revision contract for assignments.

## Client behavior

Save before preview. Show one pending preview per account, expiry, replacement impact and safe destination. Bind confirmation to the selected source. From Phase 10 require an Idempotency-Key on import. Same owner, key and payload replay the authorized job. A changed payload conflicts. Poll with backoff, stop on terminal state or unmount, and resume from history. Keep legacy Research routes synchronous.

Use routes.owned and the existing error envelope. Shared credentials without an individual subject receive 403 and non-JSON schema requests receive 415. Map malformed input to 400, missing authentication to 401, policy rejection to 403, hidden or unknown resources to 404, stale revisions, replaced previews and duplicate conflicts to 409, upstream fetch failures to 502 and unavailable storage or models to 503. Reserve 413 and 429 for newly enforced request-size and rate limits. Never echo raw upstream responses. On conflict reload state and require a new decision.

## Compatibility and execution details

- Existing [Research controls](../../../web/src/research-collections.tsx) send `{url}` to public discovery and preview, `{page_id}` to Confluence preview, `{path}` to SharePoint preview and `{preview_id}` to each import. Use GET `/research/targets` for configured capability hints. Reauthorize on every server operation.
- New public source creation accepts a URL of 1–1024 characters and a trimmed name of 1–120 characters. Enforce valid syntax, supported file kind and approved root without DNS on save. Use extra-forbidden schemas. GET handlers accept the existing limit and UUID cursor arguments. Reject query parameters on mutations. Define the archive precondition as a quoted positive integer in If-Match. Return 400 for absent or malformed values and 409 for stale values.
- Bind purpose, owner, source, config revision, operation, provider namespace and confirmed crawl budget to the pending preview. Legacy endpoints must reject managed tokens and vice versa before a fetch or index. A new preview in either UI supersedes the old one. Do not allow setting changes to redirect a pending job.
- From 10, return 202 with job_id and status URL. Resolve replay before checking a spent preview, after current authorization. Retry transient failures only within the original authorization window. A new attempt after terminal failure needs a fresh preview and key. Poll authorized job details after reload. A cancellation after successful publication returns the committed outcome.
- Phase 13 adds bounded page results at GET `/website-crawl/sources/{id}/pages` with the same cursor scheme. Report original page URL, state, revision, last check, exclusion reason and eligible document reference. Phase 15 adds GET `/website-crawl/sources/{id}/pages/{page_id}/revisions` for safe revision metadata. Verify the parent relationship before returning either list.
- For Phase 14 route by explicit provider before public validation. Accept only URLs that round-trip through the configured connector's canonical representation. Extract the exact Confluence page ID or SharePoint library-relative path. Never forward arbitrary URLs, query parameters or browser credentials to a connector.
- Phase 16 accepts deployment-approved positive intervals only. Return the allowed choices and effective next check. Preserve existing PUT `/research/sync/<did>` for unmanaged documents. Route managed schedule changes through the same authority or reject with a safe conflict and UI guidance.

## Phase 04 wire types

The settings API uses the following shapes. A saved record describes configuration only. The allowed flag reports whether its URL currently satisfies the settings policy. It grants no network access. Timestamps are ISO 8601 strings. A successful archive returns no document data.

```ts
type Create = { name: string; url: string; provider?: "url"; mode?: "single" };
type Update = { expected_revision: number; name?: string; url?: string };
type Source = Required<Create> & {
    id: string;
    revision: number;
    allowed: boolean;
    created_at: string;
    updated_at: string;
};
type Page = { items: Source[]; next_cursor: string | null };
type Archived = { archived: true; documents_retained: true };
```

POST the create example above. PATCH the returned ID with `{"expected_revision":1,"name":"Updated manual"}`. At least one changed field must be supplied. For an archive after this edit send DELETE without a body and `If-Match: "2"`. Archived sources disappear from the active list. Existing personal documents remain. No network operation is exposed in this phase.

## Website Setup Wizard

Open **Website Crawl Agent → Start website setup**. Choose a saved public website or register a new one. Access validation, discovery, import, assignment and scheduling each require a separate action.

1. **Register website.** Save the name and final HTTPS address inside an approved directory.
2. **Validate access.** Check that the crawler can read the HTML page. For a redirect, use the final destination URL.
3. **Find discovery indexes.** Review approved sitemap and `llms.txt` addresses for this host. Validate individual indexes to inspect their link counts. Counts can include nested indexes, duplicates or out-of-scope pages. Use Internal links if no index is approved.
4. **Set crawl rules.** Choose a directory containing the entry page, set limits and exclusions, then authorize discovery.
5. **Discover and select.** Select eligible pages and preview the selection.
6. **Import knowledge.** Check the selected addresses before confirming. Closing the wizard leaves submitted jobs running. Use Website Crawl to monitor them.
7. **Verify saved knowledge.** Review searchable revisions from the submitted job and the website’s saved knowledge. Resolve failures before relying on coverage.
8. **Assign to agents.** Optionally create or choose a collection, select the marked revisions and agents, and save. Start a new chat to use the assignment.
9. **Schedule updates.** Optionally choose an approved interval for a complete discovery. The external scheduler must be running. Leave both automatic indexing options unchecked for review only.

`POST /website-crawl/sources/{id}/validate` accepts `expected_revision` and an optional `index`. With no index it reads the saved seed. Otherwise it reads only an exact approved index for the same host. The response contains `kind`, `count`, `limited` and `nested`. The check uses the existing public fetch limits and isolated parsers. It does not stage a preview, persist a document or enqueue a crawl.

## Website inventories

Enabled only with `AI_KB_WEBSITE=1`. Under `/website-crawl`, GET `sources/{id}/website` returns the approved seed root, supported methods, exact same-host indexes from comma-separated `AI_KB_INDEX_URLS` and ceilings. POST `sources/{id}/discover` requires an Idempotency-Key, expected_revision, authorize=true and absolute directory. Optional absolute include/exclude prefixes, indexes, method, max_pages, max_depth, max_bytes, seconds and interval narrow the run. Metadata permissions never grant content access.

Poll the returned job URL. GET its `inventory` with limit and opaque cursor. POST eligible positions to `selection` on a completed discovery. POST the returned token and same positions to `confirm` within 15 minutes with a distinct Idempotency-Key. Replaying the same request returns the same receipt. Use the resulting job for per-page outcomes. POST an action of pause or resume to `control`, or empty POST to `cancel`. Use snapshot to ignore older responses. Invalid input returns 400, denied scope 403, missing or foreign records 404 and stale or conflicting requests 409.

## Public URL administration

In managed mode GET `/website-crawl/policy` lists personal requests or all requests for a delegated reviewer. POST a kind of directory or index, canonical url and reason. POST a decision to `/website-crawl/policy/{id}` with expected_revision, reason and action. Only edit accepts a replacement URL, during pending review. Each mutation requires a unique UUID Idempotency-Key. The reviewer-only `/website-crawl/policy/audit` records the actor, decision, revision, generation and time. Listing uses the existing cursor format. Validation performs no publisher reads.

## Coverage and refresh

GET `/website-crawl/sources/{id}/coverage` returns the current complete inventory ID, scope and time, latest attempt stage, allowed intervals, schedule generation, paginated page observations and searchable count. A null percentage means coverage is unavailable. Searchable pages require current visibility, a matching original, SQL chunks and persisted vectors. Results describe that read only.

PUT `website-schedule` on the same source with inventory_id, generation (initially 0), enabled and interval_minutes. Both add_pages and replace_pages default to false. Additions exclude pages already present in the approved inventory. Review missing pages separately. POST `retire` with inventory_id, page_id, expected_revision and Idempotency-Key to authorize a verification job. Only an explicit publisher 404 or 410 may withdraw that revision.
