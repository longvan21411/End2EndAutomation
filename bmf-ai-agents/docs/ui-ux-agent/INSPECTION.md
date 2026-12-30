# UI/UX source inspection

All paths below use the existing authenticated POST prefix `/api/ai-agent/agents/<identifier>/ui-ux/`. Assign `ui_review`, Git tree and file reads to the User Agent and grant matching repository access. No new defaults. These explicit operations run independently of Chat.

## Pin a profile

Post `{"repo":"<repository UUID>","ref":"main"}` to `profiles`. Supply the returned `revision` and `profile_id` on a repeat read to require the same evidence. Changes to the branch head produce 409. The service rebuilds inside current permissions and rejects mismatched IDs. Migration 033 stores immutable metadata under the owner and project. The optional React manifest supplement uses a matching authorized cache and can change independently of the profile.

Scans cover up to 10,000 tree entries, 64 candidate files, 1 MB combined and the Git file limit. Check limitations and per-file confidence before drawing conclusions. Static theme hints and breakpoint literals can include unused declarations. Paths subject to Git policy exclusions, including sensitive filenames, stay excluded. Only a single matching approved build with a visible client can be linked.

## Compare conventions

Post the same body to `design-system/<skill>` with an explicit [Phase 05 skill](REQUIREMENTS.md#skill-catalogue) grant. Migration 034 stores the versioned report with its token and component arrays and a foreign key to the profile. Reports contain at most 512 declarations and 128 component candidates. Their fingerprints cover the selected evidence and results.

For project scales assign [approved project sections](KNOWLEDGE.md) and the required knowledge grants. Use rule `css.padding` with value `0,1rem,2rem|.hero,.banner` to permit three exact literal values and exempt two exact selectors. Use one rule per property. Include units and omit spaces around separators. Similar keys include `css.color`, `css.font-size`, `css.line-height`, `css.max-width`, `css.gap`, `css.align-items` and `css.z-index`. Absent or conflicting guidance produces no deviations. Proposed tokens are duplicate-value candidates only.

The parser handles simple individual selectors, same-file root and selector custom properties, nested fallbacks and literal JSX variants. Resolution stops at 12 references. Source candidates do not establish computed styles, inheritance, contrast, interaction behavior or standards compliance. Inspect unsupported counts for unresolved declarations and skipped blocks such as media rules. No project code runs and no files are generated.

## Disposable browser inspection

Build the runner using [the existing offline instructions](../react-node-agent/BROWSER_DEBUG.md). Configure exactly one matching `AI_BROWSER_TARGETS` entry with the project, repo UUID, revision, visible frontend client path, app and runner image digests. For each authorized user, copy that object with an additional `subject` field into the JSON array `AI_UI_INSPECTION_GRANTS` on the API and worker. Empty or invalid configuration denies use. The User Agent needs the profile grants above. React debugging has independent permissions.

Post the following to `inspections` with real identifiers.

```json
{
  "scenario": "inspect-v1",
  "operation_id": "<new UUID>",
  "repo": "<repository UUID>",
  "revision": "<40-character SHA>"
}
```

Run `python -m services.ai_agent.run_browser` on the isolated worker. Post `{"action":"status"}`, `{"action":"artifact"}` or `{"action":"cancel"}` to `inspections/<run_id>`. Reuse the same operation ID for network retries. Use a new one to intentionally repeat a terminal run. Each audit and its findings live inside the existing 24-hour job record with the request ID, build, scenario digest and profile identity. Revoking the deployment grant blocks execution and retrieval.

Only the guest root and optional app.js on port 4173 may be fetched, once each by GET with the matching x-source-revision header. The scenario waits for composer and send test IDs and tries focus, with 4-second step and 40-second job limits. No form submissions. The worker reports visibility, focus, accessible role, allowlisted or masked name, geometry, font size, colors and clipping at 1024 × 768. A pass covers these checks only. Blocked runs and timeouts are missing evidence.

## Protected screenshots

Phase 07 is **blocked on live verification**. The feature is disabled by default. Keep secrets out of tracked files. Use migration 035 and the same private Fernet key in `AI_UI_MEDIA_KEY` on the API and the worker. Assign `ui_screenshot_analysis` alongside the inspection prerequisites. The API stores encrypted sanitized PNGs outside the web root in PostgreSQL. Expiration follows the job, with cascading removal on sweep or profile deletion. Thumbnails exist only for the duration of a request.

In `AI_UI_MEDIA_GRANTS`, start with the exact inspection grant, including subject and pinned images. Each subject and target combination must match one policy. Add only the fields needed.

| Policy field | Meaning |
|---|---|
| `capture` | SHA-256 of the exact previously reviewed masked PNG bytes for this disposable build. Missing or changed digest blocks capture. |
| `references` | Map of approved original PNG SHA-256 digests to 1–32 mask rectangles, each expressed as [left, top, width, height] in source pixels. Require at least one valid mask. |
| `download` | Explicit permission for masked PNG and thumbnail delivery. Defaults to false. |
| `vision_capable`, `vision_endpoint`, `vision_deployment` | Operator confirmation that the configured BMF endpoint and deployment support low-detail image input. HTTPS and exact match required. |
| `transfer`, `max_tokens` | Separate permission to submit the sanitized image and a maximum of 1–128 output tokens. Off by default. |

Only approve an independently reviewed guest fixture after checking that masks cover all sensitive areas. Never approve a digest obtained from an unreviewed request. Changes to the configuration invalidate delivery. Use a new run for a revised policy.

Submit the inspection with scenario `capture-v1`. The runner masks inputs, selects, text areas, editable and data-sensitive regions before it emits any bytes. Images must fit the broker's 32 KiB output bound and the 30,000-character encoded capture limit. No arbitrary navigation. Capture records contain a timestamp, CSS viewport, scale, color scheme preference and font readiness. The artifact returns a screenshot handle. Geometry observations identify an image digest and normalized [left, top, right, bottom] coordinates. The overlap check compares Send with the composer and a single heading. Clipping is based on scroll versus client dimensions.

POST to `inspections/<run_id>/screenshots` with an action and handle. All actions require current owner, project, repository, inspection and media authority. Use `describe` for the evidence, `download` or `thumbnail` for masked PNG, and `purge` to remove an image. For a separate reviewed reference use `{"action":"reference","png":"<base64>"}` without a handle. Limits are 120,000 base64 characters, 2,048 pixels per side, 2 million pixels total and one RGB or RGBA PNG frame. Metadata is removed on re-encoding. References have no inferred DOM geometry.

### Review a saved analysis

Use `{"action":"describe","handle":"<UUID>"}` before requesting vision and after reopening a screenshot. This read never contacts the model. Geometry observations remain available independently of vision. Before a request, the reason indicates the first missing prerequisite.

| Reason | Required action |
|---|---|
| `vision_not_confirmed` | Confirm image support on the approved deployment. |
| `transfer_disabled` | Obtain the separate transfer grant for this target and user. |
| `no_budget` | Assign a positive output limit up to 128 tokens. |
| `provider_unconfigured` | Check BMF configuration on the API. |
| `https_required` | Configure a trusted HTTPS endpoint. |
| `deployment_mismatch` | Check the approved endpoint and deployment against BMF settings. |
| `consent_required` | Request explicit permission before submitting the masked image. |

A reserved request shows `pending`. The stored outcome is a region-linked `hypothesis`, `failed` with a generic failure reason, or `unavailable` for unexpected output. The service discards free-form replies. Repeating the request returns `already_requested`. Read the original result with `describe`. A request interrupted after reservation can remain pending until expiry. Check the original request ID before taking any further action.

The `usage` field reads the existing owner-scoped BMF ledger for the request. It is null when a unique successful provider record with token counts cannot be confirmed. Never treat null as zero. Purging removes the saved analysis along with the screenshot and preserves usage history.

### Live verification gate

Only after explicit approval to transfer a reviewed test fixture, send `{"action":"vision","handle":"<UUID>","consent":true}` once. Results are limited to a whole-image layout hypothesis. Missing capability, budget or consent leaves deterministic observations available. The API reserves one request per image, disables provider retries, and uses the existing BMF usage meter. Provider failures retain the reservation. Check the returned request ID against `ai_agent_token_usage` for a single successful provider record with role `ui_ux`, step `ui_screenshot_analysis` and actual token counts. Record only the test outcome and usage, then purge. Offline provider fixtures exercise the contract without satisfying this gate.
