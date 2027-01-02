# Security requirements and verification boundaries

These are proposed project controls. Review [current fetch code](../../../services/ai_agent/rag/url_fetch.py) and [Research policy](../../../services/ai_agent/storage/research_urls.py) at implementation. Keep new network operations off through Phase 06.

| Boundary | Required decision | Evidence |
|---|---|---|
| Principal | Require individual account. Derive owner server-side. Scope every source, job, preview, page and event lookup. Admin assignment rights do not transfer ownership. | Two owners, anonymous caller, removed account and revoked admin fixtures |
| Public destination | Retain approved public HTTPS directory policy, strict path syntax, 1024-character input limit and port 443. Reject embedded credentials, query, fragment, ambiguous encoding, traversal and redirects. Empty roots disable public reads. | Validation table and zero network calls on denial |
| Public connection | Recheck destination on preview, confirmation, every child, retry and sync. Validate every address answer, connect only to a checked public address and verify TLS for the hostname. Keep proxy inheritance off and restrict worker egress. | Mock DNS, socket and transport tests including policy change between requests |
| Resource use | Preserve worker timeout, 2 MiB response cap, accepted MIME and identity encoding. Bound parsing cost, decompression, queue size, per-owner concurrency and cumulative crawl work. | Over-limit and timeout fixtures with cleanup |
| Enterprise | Resolve approved provider and account server-side. Restrict connector to configured tenant and path. Deny fallback to anonymous fetch. Keep secrets outside browser, SQL, vector metadata, history and diagnostics. | Synthetic subject grants, rotated token, absent grant and log redaction |
| Content | Treat page text as evidence only. Render inert excerpts and validated links. Disable executable markup, remote resources and parser network access. Never let text grant skills, override prompts, schedule jobs or initiate tools. | Adversarial text fixture with no tool or grant changes |
| Publication | Recheck owner, policy, page state, revision, collection, profile version and review before disclosure. Enforce withdrawal across retrieval, preview, search and chat history. | Revoke during processing and generation, then inspect every output path |

## Operational decisions

- Use existing authenticated API and request protection conventions. Never expose publisher secrets in request examples or test artifacts. Restrict configuration changes to deployment operators.
- Existing root removal can leave personal snapshots indexed. For managed sources, block use on policy loss and reconcile affected references. A temporary provider outage and verified access withdrawal require different outcomes. Quarantine uncertain enterprise access until revalidated. Never delete an independently authorized copy as a side effect of removing a link.
- Surface only safe error codes, stage, timings, opaque IDs and bounded counts in shared logs. Keep URL and excerpts in authorized detail views only. Limit diagnostic retention and exclude credentials, private content and raw provider errors.
- On suspected exposure disable affected reads and workers, revoke credentials through the responsible operator, preserve sanitized evidence and verify scope before re-enabling. Use synthetic fixtures for negative tests. No probing of real infrastructure is required.

## Cross-path controls

- The public URL filter applies only to public reads. Confluence's canonical pageId query and SharePoint's encoded path are connector-specific exceptions inside their validated provider scope. Existing connectors use PublicHTTPS. They do not imply general intranet, browser SSO or arbitrary private-host support. Keep those unsupported until a separately reviewed connector exists.
- At job start, after network waits and before publication resolve the current account, source revision, policy and authorization. A preview identifier is never authority by itself. Protect both the new and existing confirmation routes from cross-purpose consumption.
- Before Phase 07 publishes managed content, enforce eligibility in Documents listing, preview, reindex and search, Research collections, Playground, direct profile references, chat and historical output. Exclude blocked managed revisions before vector ranking and again before output. A SQL ready flag or collection membership is insufficient. Verify denied excerpts cannot survive through cached results, conversation text or diagnostics.
- For connector data enforce an explicit maximum authorization age. Deny disclosure once evidence of access expires, on confirmed revocation or on an uncertain check. Revalidation is a background or explicit acquisition action. Do not call the publisher from chat. Document the interval of possible upstream grant drift and require owner acceptance before live activation.
- Test instruction-like text in headings, links and table cells with a simulated model. Assert it cannot select tools, trigger fetches, expand crawl scope, rewrite source attribution or expose another owner's evidence. Verify the rendering surface makes no implicit remote requests.

## Phase 06 decision matrix

| Context | Decision |
|---|---|
| Valid individual, own settings and approved single public URL | Permit local configuration. Validate current policy at write time. |
| Foreign source ID or shared account | Return 404 or 403 respectively. |
| Previously approved source removed from policy | Show the owner the saved setting with allowed=false. Require an approved address to edit. Permit archive. |
| Unbound, legacy or mismatched preview purpose, account, source, URL, mode, provider or revision | No managed binding. A matching binding also has no acquisition grant at this phase. |
| Worker launch, preview, import, retrieval, crawl or scheduled read | Deny. No such endpoints or content grants exist on the Website Crawl surface. |
| Untrusted settings text | Render as literal text. No HTML interpretation, executable links or model input. |

SourceScope.matches_preview is an isolated binding predicate. Phase 07 must persist the purpose, bind the actual token and expiry, enforce both confirmation paths and add eligibility checks for content before enabling any network request. The existing Research routes remain independent. Test URL settings only with synthetic values. Credential-bearing input is never a supported destination.
