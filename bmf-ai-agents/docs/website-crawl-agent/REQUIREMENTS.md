# Website Crawl Agent requirements

The owner supplies a URL through Agent Management → System Agents → Website Crawl Agent → Knowledge Sources. Saving validates configuration. Preview and explicit import authorize the initial acquisition. Processing proceeds automatically after confirmation. An approved schedule may subsequently refresh without a new click. Chat reads stored evidence.

| ID | Required outcome | Phases |
|---|---|---|
| R01–02 | Register Website Crawl Agent under System Agents with reserved role `website_crawl`. | 02 |
| R03–05 | Send the entered URL in a typed API body. Adding a page within policy requires no code or deployment edit. | 04–07 |
| R06 | Manage independent sources with separate state, settings and history. | 03–05, 10 |
| R07 | Fetch, extract, clean, chunk and index after approval. | 07–10 |
| R08–09 | Persist SQL records, originals and Chroma vectors across restarts. | 03, 09, 18 |
| R10 | Refresh manually and by opt-in schedule. | 07, 16 |
| R11 | Detect duplicates and record changes without silent changes to collection pins. | 09, 15 |
| R12 | Default to one page. Bound opt-in traversal by directory and resource limits. | 07, 13 |
| R13 | Read approved enterprise sources with account-specific access. | 14 |
| R14–16 | Research retrieves authorized stored evidence for eligible User Agents with original URL, document revision and provenance. | 11–12, 15 |
| R17–18 | Centralize management, status, progress, history, errors and recovery. | 05, 10, 16 |
| R19 | Enforce account isolation, network policy, secret handling and untrusted-data boundaries throughout. | 02–18 |
| R20–21 | Reuse verified modules and preserve existing agents, data, APIs and unrelated work. | 01–18 |

## User acceptance journey

Save two approved URLs, preview one, confirm import and watch it become ready. As the owning administrator, assign its revision through a private collection. Ask a supported question with publisher access disabled in the fixture and inspect the citation. Check that another account cannot see the source. Restart services and repeat. Change the fixture page, refresh, inspect the new revision and explicitly renew the collection selection. Remove the source and verify access and cleanup outcomes.

Single-page acquisition and authorized retrieval define the Phase 12 milestone. Crawling, enterprise sources, revision history, unattended refresh and release qualification follow. No public sharing, arbitrary browser automation, model training or automatic official publication is implied.

## Role and scope decisions

An individual may manage their own approved sources. Current collection assignment and assigned-pin consumption require the owning account to retain administrator access. Test the independent personal Documents path separately. Profile assignment never shares an owner's private library across accounts.

Preserve the user-entered safe URL and connector-canonical origin. Display a conflict for identical content under another origin when provenance cannot be represented. Do not silently credit the first URL. Scope manual refresh to the selected source and scheduled checks to already approved pages. A fresh crawl requires new scope confirmation.
