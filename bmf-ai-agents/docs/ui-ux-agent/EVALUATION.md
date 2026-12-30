# Layout and task evaluation

Use the [inspection setup and scope](INSPECTION.md#disposable-browser-inspection) for each scenario. Rebuild the offline runner and update the approved digests. Grant the named UI/UX skills to the project in addition to the profile and inspection permissions. No scenario relies on live model inference. Results live in the existing job artifact, subject to reauthorization and expiry.

## Responsive design

Submit `responsive-v1` with `ui_responsive_analysis`. Matrix version 1 includes 320, 768 and 1440 CSS pixels, portrait and landscape, RTL, double CSS zoom, double text size, a long German control label and reduced motion. Test the three smallest supported project breakpoints at the boundary and one pixel either side. Media units use 16px for rem and em. Widths outside 241–2047 and extra breakpoints appear as omitted. Omitted or failed cases block complete coverage.

These are Chromium emulations. The probes examine the page and the first sidebar, modal, table, composer, Send control and navigation link or button. Only explicit `data-allow-scroll` containers with horizontal auto/scroll overflow exempt contained overflow. Findings identify possible issues, including targets below 24 CSS pixels, center spacing and center-point occlusion. Inspect each affected environment before deciding whether behavior is intentional. The probe does not certify touch accessibility or device compatibility.

## User journeys

Submit `journey-v1` with `ux_user_journey` to execute nine guest tasks. Each starts in a separate context. The fixed actions use the composer, send, optional confirm, reply, loading, error or empty and retry test IDs. The app must use same-origin fetch POST /api/chat. The browser intercepts this call before transport and supplies synthetic responses, including an interrupted response stream. Other submissions are denied. Evidence covers actual frontend behavior under controlled conditions. It provides no backend, persistence or human performance evidence.

Results compare ordered expectations with observations and record impact and retest instructions. Enter and Send are independent probes. Leaving the draft intentionally is an abandoned task. An explicit confirmation before sending is an expected step. The refresh probe checks draft retention, and keyboard navigation measures forward movement and backtracking. The loading sample is at about 45 ms against a 200 ms simulated response. Durations include explicit probe waits.

Additional grants select views within the same report. Use `ux_review` for priorities, `ux_navigation_analysis` for the navigation and refresh path, `ux_form_analysis` for draft and validation behavior, and `ux_feedback_analysis` for response and recovery. `ux_persona_analysis` gives a hypothesis and `ux_usability_test` produces a moderated script. Do not treat these as participant data. The endpoint rejects custom actions and participant feedback.

## Visual regression

Apply migration 037 and rebuild the browser worker. Use the [protected capture instructions](INSPECTION.md#protected-screenshots) and grant `ui_visual_regression` and masked download authority. No vision call is made. Keep the original build, runner, media policy and inspection grant explicitly authorized for comparisons across revisions. Only the candidate must match the current Git head. Both must share the current repository permissions and assistant configuration.

POST to `/api/ai-agent/agents/<identifier>/ui-ux/visual` with the capture handle, its sanitized digest and an action.

- `compare` reports the active version, revisions, fraction changed, normalized areas and number of luminance blocks over tolerance. Add `"overlay":true` for a base64 transparent PNG marking above-threshold pixels. Overlays are generated on demand.
- `history` returns up to 50 recent decisions for this environment.
- `approve` requires the current `expected_version` (zero initially) and membership in `AI_AGENT_APPROVERS`. Only a passing capture can be approved. A changed candidate cannot replace a valid baseline.
- `rollback` also requires `restore_version` and approver authority. It rechecks the prior capture and appends a decision. A stale version returns 409.

The comparison key includes the project, owner, repository, scenario, focused state, viewport, scale, Chromium version, runner image with its bundled font, locale, color scheme, mask policy and rectangles. Missing evidence or incompatible keys yield `uncomparable`. Captures with additional font faces, unknown mask geometry or more than 25% cumulative mask area are excluded. Mask approval remains tied to reviewed bytes. Baselines expire with the original job and purging clears the associated handle.

Method 1 flags a change when more than 12 pixels differ by over eight levels in any RGB channel, or any 8 × 8 block changes mean weighted luminance by more than four levels. These are fixed engineering tolerances, not measures of user perception. Repeated capture tests use the same controlled build environment.

## Generate and review a design

Apply migration 038. Start from a permitted inspection artifact with a finding fingerprint in `findings` or an accessibility entry in `checks`. Retain access to that inspection. Grant `ui_wireframe`, `ui_mockup` or `ui_prototype` for the corresponding output. Changing kinds requires access to both versions. Grant `ui_design_handoff` separately for approved JSON exports.

Send authenticated JSON to `POST /api/ai-agent/agents/<identifier>/ui-ux/inspections/<run_id>/designs`. The owner, project, Git policy and build are verified on every action. The following request uses placeholders for a new operation UUID and a real finding fingerprint.

```json
{
  "action": "create",
  "kind": "prototype",
  "layout": "inline",
  "operation_id": "<UUID>",
  "findings": ["<fingerprint>"]
}
```

Choose one to eight findings. The layout is `inline` or `stacked`. The kind is `wireframe`, `mockup` or `prototype`. The deterministic renderer generates a proposed chat workspace. Its palette and spacing are candidates, and its annotations refer to the selected evidence. The template does not ingest user HTML, external assets, arbitrary components or executable model output. Image generation is marked unavailable.

Use the returned `proposal_id` and `digest` on each subsequent operation.

| Action | Behavior |
|---|---|
| `review` | Compare current findings with their proposed changes, alternatives, focus order, breakpoints, copy and acceptance checks. Inspect decision and supersession status. |
| `preview` | Receive sandboxed HTML with a network-denying content policy. Keep the sandbox when embedding. Use Tab and the arrow keys on Preview state to switch between empty, loading, success and error. Prototype Send and Retry open a local simulated response. Neither transmits data. Both controls remain disabled in static designs. |
| `revise` | Include new creation fields and a fresh operation ID alongside the parent ID and digest. Creates a new immutable version. Earlier versions remain reviewable. |
| `approve` or `reject` | An authorized owner listed in `AI_AGENT_APPROVERS` supplies a short `rationale`. Only the current version can receive one decision. No repository or execution permission follows. |
| `export` | Download the current approved specification and digests as design-handoff.json. The server checks the source and preview digest again. |

Replaying a creation or revision with the same body and operation ID returns that version. A conflicting operation, stale approval, altered preview or unapproved export returns 409. Removed or expired evidence is inaccessible. The specification and decisions expire with the original inspection. No repository changes, live model calls or usage rows are produced.

## Management workspace

Open Agent Management → System Agents → UI/UX Agent and choose an authorized User Agent. Select a repository and branch. The workspace resolves the current commit and permitted build on Flask. A missing worker poll means completion is uncertain. Only an operator-approved deployment can run a browser scenario.

Use UI Audits to start an audit, then Refresh audits to see queue changes. Cancel a queued or running audit or inspect a retained result. The project, selected branch, view, status, page offset and evidence link survive refresh. Review evidence, assign a finding to yourself, record a disposition, inspect manual tasks, or export the current report. Review does not rewrite the recorded result. Expired evidence drops out of history. A missing score means coverage, manual review or a denominator is missing. Rates are observations for that specific matrix or journey only.

Use Screenshots to inspect masked evidence and Visual Regression to compare compatible captures. Approvers review a version before approving a passing baseline. Design Studio uses up to eight filtered findings for a new or revised specification. Select a version to review its evidence and decision. Approved exports require the handoff grant. Implementation History exposes design versions. Repository handoff remains a Phase 16 concern.

To retain guidance, select an approved design, choose its original finding and enter a rule, preference or exception with rationale and expiry. Confirm consent. Approvers can publish, resolve a conflict or reject. Authors can withdraw consent or delete the decision. See [retention and access](KNOWLEDGE.md#reviewed-project-decisions).

POST `/api/ai-agent/agents/{project}/ui-ux/workspace` with an empty object for capabilities or supply repo, ref, scenario, status and offset for ten retained audits at a time. POST `inspections/{run}/triage` with finding and disposition (assigned, confirmed, retest, resolved). Migration 040 stores attributable review history under job retention.

For a disposable full UI check, build the web app and set RUN_UI_WORKSPACE=1 with a compatible CHROMIUM_PATH and BROWSER_TEST_IMAGE, then run `bash scripts/check-browser-jobs.sh tests.test_ui_workspace`.
