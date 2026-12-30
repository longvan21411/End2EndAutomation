# Accessibility evaluation

The `accessibility-v1` guest inspection uses an isolated Chromium build and axe-core 4.10.3. It runs independently of screenshots, BMF and media transfer. It checks selected aspects of [WCAG 2.2 A and AA](https://www.w3.org/TR/WCAG22/) and keeps human observations separate. No score or job result establishes conformance.

## Run a scan

1. Apply [migration 036](../../../services/ai_agent/storage/migrations/036_ui_accessibility.sql) in the intended environment. Install the locked web dependencies and rebuild the [inspection runner](INSPECTION.md#disposable-browser-inspection). Update the approved runner digest in both target and inspection grant. Retain the same subject, build and Git restrictions as other inspections.
2. Grant the authorized User Agent `ui_review`, `ui_accessibility_audit` and the [profile prerequisites](INSPECTION.md#pin-a-profile). Existing configurations receive no additional grants.
3. Send an authenticated POST to `/api/ai-agent/agents/<identifier>/ui-ux/inspections`. Use `{"scenario":"accessibility-v1","repo":"<UUID>","revision":"<SHA>","operation_id":"<UUID>"}`. Reuse the operation ID for retries. The browser worker accepts only its fixed guest route and actions.
4. Run the browser worker and POST `{"action":"artifact"}` to the same path with `/<run_id>` appended. Review the scope, rule results, partial coverage and outstanding manual tasks. For a changed build, create a fresh approved run.

The [rule map](../../../services/ai_agent/runner/accessibility.py) identifies criteria, impact and remediation. The [runner](../../../services/ai_agent/runner/accessibility.cjs) checks accessible names, labels, roles, required attributes, semantics, text alternatives, language, title and contrast. It probes the composer and Send keyboard path, visible outline, modal focus, error associations and live region markup. These probes cover the initial state at 1024 × 768. They do not submit forms. A detected live region cannot prove that an update was spoken.

Results separate `pass`, `fail`, `needs_review`, `unavailable` and `inapplicable`. Counts are observations. A document can have both passing and failing nodes for a rule. Element numbers are one-based positions in document order at scan time. Raw HTML, accessible names and selectors stay inside the worker. For each axe rule and outcome the first four nodes are retained. Additional nodes, missing rules, frames and shadow contexts mark coverage partial. The scope marker describes coverage and carries no WCAG criterion. Manual tasks remain visible even for a successful automated run.

## Manual keyboard and screen-reader walkthrough

Use the [standalone fixture](../../../tests/browser/accessibility.html) for the phase gate. Open it directly in your browser with your screen reader enabled. No server, network access or project data is required. Record the reviewer, browser and version, assistive technology and version, device and observed behavior. For project reviews, use the exact approved build corresponding to the run.

| Task | Procedure and observation to record |
|---|---|
| keyboard | Start at the top. Press Tab to Message and then Preview. Check visible focus, reverse with Shift+Tab and move forward again. Record missing stops or traps. |
| screen_reader | Press Enter on Preview with an empty Message. Record the control names, focus, invalid state and the error actually spoken. Listen for delayed feedback after closing the preview. |
| focus_return | Type a harmless draft. Tab to Preview and press Enter. Check the dialog title and Close button. Press Escape. Record where focus returns, whether the draft remains and what the status says. |
| alternatives | Navigate by images. Where present, compare meaning with the alternative and check decorative silence. Record inapplicable if there are no images. |
| comprehension | Explain the next step, how to recover from the error and whether a message was sent. Record any uncertainty. |

Keep the account of what happened separate from expected behavior. An automated keyboard run or a browser accessibility tree cannot attest to speech output.

## Record a project review

POST to `/api/ai-agent/agents/<identifier>/ui-ux/inspections/<run_id>/reviews` as the authorized owner. Supply `task` from the table, `browser`, `technology`, `outcome` from the five statuses and `observation` of 5–600 characters. Keep personal data, prompts and secrets out of observations. The server attributes the review to the authenticated subject. The reviewer cannot be set by the client.

The artifact response keeps the manual review alongside the immutable automated report. It returns the latest ten records per task and lists unfinished tasks in `manual.outstanding`. Missing, unavailable and uncertain outcomes remain outstanding. Completed failures remain visible. The identical submission is idempotent. The job's expiration and deletion also remove its review records. No review changes the automated result or grants additional access.
