# Traceability and verification

Use typed, versioned relationships. Requirement-to-requirement relationships express refinement, dependency, duplication or conflict. Artifact links express realization by design or code, acceptance by a criterion, coverage by a case or observation in a run. Validate both endpoints and expose the same authorized edge in both directions. Changes invalidate current applicability while preserving historical evidence where allowed.

## Example

A baseline contains R1, R2 and R3. R1 and R2 have reviewed cases. Only R1 has passed all required cases on build B. R3 has no case. Planned coverage is 2/3. Verified test coverage is 1/3. A second passing run for R1 must not change the numerator.

- Denominator — distinct applicable requirement versions in the selected authorized baseline. Show scope, exclusions and completeness. With no eligible versions display unavailable.
- Linked coverage — distinct versions with at least one confirmed current link of the selected type divided by the denominator.
- Planned coverage — distinct versions with reviewed current cases divided by the denominator.
- Verified test coverage — distinct versions with a nonempty required case set and current passing evidence for every required case on the selected build divided by the denominator. Unresolved conflicting results block a pass.
- Report stale, missing, failed and partial evidence separately. Never infer full-project coverage from a restricted subset.

## Evidence rules

Each case needs a criterion, prerequisites, synthetic inputs, steps, expected outcomes and cleanup. Generated cases have no execution status until linked to a trusted run. Preserve build, environment, run ID, time, result and artifact digest. A source reference supports a code observation. Runtime claims need observed behavior. Human verification decisions are distinct from computed coverage. Expired or inaccessible evidence cannot support a current verdict.

## Phase 13 operating guide

Follow the [workspace conventions](QUALITY.md#phase-09-conflict-reports). Assign `requirement_linking`, `traceability_analysis` and `coverage_analysis`. A decision owner or review role confirms a link with POST `/links`, a pinned `source`, `profile_revision`, `rationale` and one relation.

- For `requires`, `refines`, `duplicates` or `conflicts`, supply a second pin as `target`.
- For `criterion`, supply a ready `story` record UUID and `criterion` ID for that source. Keep criterion generation access.
- For `design`, `commit`, `case` or `run`, supply the operator inventory key as `artifact` and its exact `digest`.

The server reads `AI_REQUIREMENT_EVIDENCE` as a JSON array matching the [Artifact schema](../../../services/ai_agent/agents/requirement_traceability.py). Default empty. Operators supply unique immutable keys, project, subjects, revision, kind and SHA-256 digest from reviewed artifacts. Use a new key for every revision. Only include independently reviewed cases and trusted run reports. Pin runs to a case key and digest, build, environment, observation and expiry times and outcome. Git pins require the assigned repository UUID, permitted ref, commit revision, file path, line range and Git file read grant. Configure no secrets. Invalid or inaccessible inventory cannot establish a pass.

POST `/traceability` with `baseline` UUID, `profile_revision` and optional `build`. This is a read. Use `reverse` with a returned endpoint or `link` with a record UUID to restrict edges. Totals describe the selected baseline. Set `export` true for private JSON. The graph checks both endpoints, deduplicates paths and bounds reads to 256 confirmations. A partial result cannot establish verification. Revoke the grant or inventory entry to remove access. No provider upload, execution or release action occurs.

## Phase 15 test plans

Keep the [story grants](QUALITY.md#phase-12-stories-and-criteria) and add `test_scenario_generate`, `test_case_generate` and `test_coverage_analysis`. POST `/cases` with the story record UUID as `story` and the current profile revision. A plan contains at most 256 data-only proposals. Boundary samples describe observations against the source limit. An out-of-range sample identifies a violated constraint without inventing recovery behavior. Failure scenarios use simulated events. Duplicate or incomplete criteria require correction.

After the story is ready, a decision owner or reviewer can POST `/case-reviews` with `plan` record UUID, `digest`, profile revision and `rationale`. GET `/cases/<record_id>` for current status. Review contributes current links to baseline coverage. Superseded stories and edited parent revisions invalidate the plan. No command, runner or network call executes a proposal. To link actual runs, use the exact case key and digest in the trusted inventory and the [trace API](#phase-13-operating-guide).

## Phase 16 implementation compliance

Grant `implementation_compliance` alongside the [trace skills](#phase-13-operating-guide). POST `/compliance` with `profile_revision`, `baseline` UUID and `build`. The read returns an assessment for each frozen member. Inspect `citations` for the source path, line range, exact revision or design reference and each run's build, case digest, environment, time, outcome and expiry. A current design or code observation alone cannot establish runtime behavior. Only reviewed current case pins with passing observations for every case on that build support a runtime claim. A failed required case contradicts it. Stale, unavailable, mismatched and missing evidence cannot establish support.

A decision owner or reviewer may POST `/verification` with the same selection, exact report `digest`, `decision` (`acknowledge` or `dispute`) and `rationale`. The latest 25 decisions for that digest appear separately. The assessment does not call a model, launch a test or authorize release. A Git citation does recheck the assigned provider. Removing inventory entries, revoking Git access or changing evidence invalidates prior sign-off applicability.
