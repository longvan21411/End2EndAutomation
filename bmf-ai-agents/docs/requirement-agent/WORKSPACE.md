# Requirement workspace

Open **Agent Management → Requirements**. Select a project assigned to your account with Requirement review, extraction and Research knowledge access. Individual actions also check their corresponding [grants](REQUIREMENTS.md#skill-catalogue). Use an individual credential. The workspace uses the authenticated tab and keeps the selection and draft wording in memory.

1. In **Profile**, a project administrator sets the decision owner, named reviewer and glossary. Check the full policy before changing it. Use **Knowledge** to search guidance or register a reviewed reference.
2. In **Documents**, approve a private input for import, open the source and extract each available batch. In **Requirements**, search by ID or wording and select up to 32 current drafts. Review wording and quality before sharing. Export selected revisions in JSON, Markdown, XLSX or PDF. Snapshots include source location, revisions, hashes, project, profile and request ID. Use JSON to preserve exact Unicode wording.
3. Open **Conflicts** and **Clarifications** for the selection. Inspect original evidence and open questions. A decision owner or assigned reviewer with access to the private inputs can record an answer.
4. In **Reviews**, name the goal, scope and authorized recipient. Submission shares the selected statements and packet evidence with that recipient. On a separate signed-in account open **Reviews**, inspect the packet and record the decision. The author checks the decision and freezes an approved packet under a unique name. Retrieve it in **Baselines**.
5. Use the record IDs in **Stories**, **Changes**, **Test plans**, **Traceability** and **Compliance** to follow the [review process](QUALITY.md#phase-12-stories-and-criteria), [change requests](CHANGE_MANAGEMENT.md#phase-14-operating-guide) and [evidence checks](TRACEABILITY.md#phase-16-implementation-compliance). Open **Evidence and identifiers** for the complete record. Reload current status after editing a parent.

A switch discards prior project state. On temporary failure retry before changing context. For a stale edit, retain a copy of the proposed wording within the approved workspace before refreshing. Confirm the latest version before submitting again. A denied request clears the displayed project content.

## Manual accessibility walkthrough

Use an isolated build with synthetic inputs, matching grants, two accounts and a second authorized project. Record the build, operating system, browser and version, screen reader and version, reviewer and date. Record actual focus, spoken text and pass or fail for each step. Avoid recording tokens or private source material.

| Step | Expected observation |
|---|---|
| Navigate to Requirements by keyboard, choose the project and open Profile. | Project and section names, selected states and heading are announced. Focus remains visible. |
| Import a text file and extract “The server shall respond within 200 ms.” | File, consent and action controls are named. The result is announced and reachable. |
| Select the draft, inspect quality and export a snapshot. | The selection, export format and outcome are understandable without sight. |
| Submit to the second account. Inspect, approve and freeze the packet. | The reviewer can read the exact revision and decision controls. The author can find the decision and baseline after reload. |
| Exercise a stale edit, offline retry and project switch at 360 px. | The error and retry are announced. Focus can reach all controls without a trap. The old project disappears immediately. |

Automated checks run with `RUN_AI_WEB=1 RUN_REQUIREMENT_WORKSPACE=1 AI_WEB_GREP='Requirement workspace private baseline' bash scripts/check-ai-rag.sh`. Set `CHROMIUM_PATH` when using an installed browser. The [browser fixture](../../../web/tests/requirements.spec.ts) covers the two accounts and recovery paths. Record the manual walkthrough separately in the [register](IMPLEMENTATION_STATUS.md).

## Phase 18 reporting

Enable `requirement_report` alongside specification generation, conflict and quality grants. Open **Report** in Requirements or POST the current `profile_revision` to the sibling `report` endpoint. The read-only request expires after ten seconds of computation. Retry to recompute after an interruption. The server rechecks the grant before delivery and stores no report or download link.

Version 1 counts the caller’s current drafts in this profile. Coverage divides distinct current revisions with a recorded quality analysis by all current drafts. Empty selections have no ratio. Open blockers exclude dismissed and stale findings. The latest 20 analyses include finding counts, gaps and request IDs for Flask Requests. The two newest baselines show how many pins are still current and the change in member count. Use Search and the selected JSON export to inspect individual pins.

Usage covers this account’s Requirement role across the project's non-playground workflows, including earlier profiles. The last 20 ledger entries carry activity, status, workflow, event and request references for tracing in the existing explorer and token views. Totals use the same provider aggregates as Agent Management. A local analysis makes no provider call. Absent ledger rows mean no data. Missing measurements leave partial totals and pricing stays unknown. Report requests never send documents to a provider.
