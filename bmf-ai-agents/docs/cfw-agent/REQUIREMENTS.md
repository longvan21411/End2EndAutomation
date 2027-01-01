# Requirements and review criteria

All examples use fictional fixtures. A project maintainer must establish which systems, APIs and repositories actually belong to CFW.

| ID | Required behavior | Measurable example | Phases |
|---|---|---|---|
| R01 | Preserve selectable identity, project boundaries and pinned sessions | Editing a profile forces a new session and the old turn cannot acquire new privileges | 01–02 |
| R02 | Answer from current, authorized project knowledge and scoped terminology | Two projects use the same acronym. Only the selected definition and its citation appear | 03–04 |
| R03 | Explain component responsibilities, dependencies and architectural decisions | A component has a cited owner and a path to a service or an explicit unknown | 05 |
| R04 | Resolve repository history, source locations and behavior | A moving branch invalidates a symbol result until the revision is reconfirmed | 06, 08 |
| R05 | Distinguish business intent, system obligation, software detail and approval | Changing a reviewed revision removes its current approval claim | 07 |
| R06 | Trace API contracts, frontend interactions, backend paths and UI evidence | A documented route that differs from implementation yields both citations and a conflict | 09–10 |
| R07 | Explain build, deployment, CI and test evidence | A passing run on a different build contributes zero current passes | 11–12 |
| R08 | Investigate failures and changes without overstating cause | Rank hypotheses, show contradictory evidence and recommend a bounded next check | 13–14 |
| R09 | Traverse confirmed requirements, code, case, defect and release links both ways | Only authorized current edges count. Reproduce coverage from a versioned export | 15 |
| R10 | Capture reviewed project lessons | A correction remains a proposal until a separate authorized review | 16 |
| R11 | Delegate explicitly with bounded cost and recovery | One failed specialist leaves other evidence available. A duplicate job incurs no extra successful call | 17 |
| R12 | Provide an accessible project workspace | Switching projects clears detail, caches and pending results before rendering | 18 |
| R13 | Explain usage, latency, quality and evidence gaps | Reconcile every measured call with its original ledger ID, including failed attempts | 19 |
| R14 | Release only a reviewed scope with recovery evidence | A failed mandatory gate yields no-go and documented remediation | 20 |

## Invariants for every phase

- Resolve the individual actor, current project and policy on the server. All data reads including search counts, citations, exports and replay obey the same scope. A denied operation returns no protected content.
- Annotate factual claims with accessible, revision-pinned evidence. Separate assumptions, conflicts and recommendations. State what is missing and which authorized source would resolve it. Never manufacture a reference.
- Preserve default CFW, FLeaT and General behavior until explicitly enabled. New code consumes project policy by ID and has no literal CFW shortcuts.
- Require explicit intent and applicable approval for edits and external effects. Preserve cancellation and retry semantics. Never upgrade advisory findings to approval or release status.
- Treat inputs and model output as data. Enforce payload limits, deadlines, redaction, auditability and accessible error recovery. Apply [security](SECURITY.md) and [operations](OPERATIONS.md) to every guide.

## Example acceptance conversation

A user asks whether a changed timeout meets a release requirement. Return the selected requirement revision and units, implementation pin, matching test evidence and build. If only a code change exists, label conformity unverified. Suggest a test for the boundary value. Never infer a passing run from the presence of a test file.
