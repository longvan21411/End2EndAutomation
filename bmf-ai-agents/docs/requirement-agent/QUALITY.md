# Quality checks and decisions

## Finding contract

Record rule ID and version, target revisions, span or missing field, severity, evidence, explanation, proposed fix and review state. Distinguish deterministic failures from model suggestions. Use stable fingerprints for retries. Preserve prior dispositions with their original evidence.

| Check | Example | Expected behavior |
|---|---|---|
| Ambiguity | “Respond quickly” | Ask for operation, latency threshold and conditions |
| Completeness | Missing responsible actor | Ask for ownership and applicable scope |
| Testability | “Easy to use” | Request an observable success measure |
| Duplicate | Equivalent wording and units | Suggest review without merging |
| Conflict | Same trigger requires both enabled and disabled | Cite both versions and ask for resolution |
| Dependency | A requires B and B requires A | Show the cycle and its effect |
| Gap | No failure behavior in a required section | Identify missing evidence and owner |

Use the project severity policy. Unresolved blocking findings prevent approval. A dismissal requires an authorized actor and rationale. Drafts may carry explicit placeholders. A model-generated value never becomes a confirmed fact through repetition.

## Lifecycle

Draft → analyzed → clarification if needed → reviewed → approved → baselined. Track implementation, verification and closure separately against a baseline and build. Return rejected work for revision. Record supersession, retirement and withdrawal explicitly.

The author proposes a revision. An authorized independent reviewer inspects the exact digest, sources, open questions and differences. A human decision records identity, time and rationale. Prevent self-approval, automated approval and approval reuse after edits. Freeze membership atomically only after rechecking all approvals.

## Output contract

Software requirements specifications include scope, stakeholders, definitions, functional behavior, quality attributes, interfaces, constraints, exceptions, acceptance links and unresolved issues. Business summaries preserve goals and owners. Stories name the actor, need and benefit. Each criterion specifies an initial state, action and observable result with a versioned source. Missing thresholds remain open questions.

## Phase 08 operating guide

The [quality API](../../../services/ai_agent/routes.py) runs synchronously on one draft under `/api/ai-agent/agents/<identifier>/requirements/drafts/<requirement_id>`. It requires individual credentials, project access, knowledge, requirement review and extraction grants. Grant only the checks needed. Both POST actions require an `Idempotency-Key` and the active `profile_revision` (zero without a profile). Retry the same body and key for the original receipt. Use a fresh key to evaluate new evidence.

- POST `/quality` with a `checks` array drawn from `ambiguity_detection`, `completeness_analysis`, `testability_analysis` and `duplicate_detection`. Omit the array to request all four grants together. The response includes the draft revision, rule version, checks run, coverage gaps and accumulated findings. Running a subset preserves other findings.
- GET `/findings` or `/findings/<revision>` to review stored results. Offsets refer to the draft wording, starting at zero and excluding the end. A missing actor or condition uses a field name. Treat outdated results as historical. After editing a peer, rerun duplicate checks on affected drafts.
- POST `/findings/<finding_id>/dismiss` with `expected_revision`, a nonblank `reason` (up to 500 characters) and, for duplicates, `expected_related_revision` from the finding. The caller needs the finding's skill. A configured profile also requires its decision owner or a reviewer role. Refresh evidence on a 409 conflict. Dismissal records the caller and time and grants no approval.

The [quality-v1 rules](../../../services/ai_agent/agents/requirement_quality.py) flag missing actors as blocking, other wording defects as warnings and possible duplicates as informational. The current profile has no severity overrides. Missing thresholds stay unknown. Duplicate review uses normalized constraints and at least 70% token-set overlap for paraphrases. It compares up to 500 current peers in requirement-key order within the same account, project and profile. A `peer_limit` gap means coverage is partial. English patterns and token overlap can miss implied requirements or flag unrelated clauses. Inspect both revisions before acting. The service never merges drafts or calls a model.

## Phase 09 conflict reports

Workspace paths below are relative to `/api/ai-agent/agents/<identifier>/requirements`. All record actions require the Phase 08 workspace access grants plus the indicated skills. Supply a fresh `Idempotency-Key` for each POST, retry the identical body with the same key, and include the current `profile_revision` (zero if absent). A selection is a `members` array of 1–32 distinct objects containing `requirement_id` and `revision`. GET the returned record ID under the same resource to retrieve a snapshot while authorized. Recompute after edits. A 409 requires checking the current versions and key.

POST `/conflicts` with a selection. Grant `consistency_check`, `conflict_detection`, `dependency_analysis` and `gap_analysis` together. Supply explicit `edges` with selected source and target UUIDs, relation (`requires` or `precedes`) and rationale. Cycles list the order that cannot be satisfied, with the starting UUID repeated. Review dependency direction before changing a requirement. GET `/conflicts/<record_id>` to inspect both endpoints via the member index.

The [local comparison rules](../../../services/ai_agent/agents/requirement_conflicts.py) match English actor and action patterns. They separate disjoint numeric bounds and opposite obligations from ambiguous triggers and unsupported units. Different named modes are treated as exclusive. Synonyms and overlapping modes need human review. A mandatory profile field absent from the selected evidence says nothing about other documents. Without complete evidence, treat absence as unknown. Limits default to 496 comparisons and 96 edges. Lower `comparison_limit` or `traversal_limit` for smaller runs. Check `partial` and `gaps` before drawing conclusions.

## Phase 10 clarifications

Use the [workspace conventions](#phase-09-conflict-reports), an active profile, all four quality and conflict checks from each phase and `requirement_clarification`. POST `/clarifications` with the conflict selection and optional `proposal`. The proposal stays unconfirmed. Inspect `questions` by decision owner and blocking or advisory group. GET `/clarifications/<record_id>` to resume with original evidence, current question states and dated decision history.

POST `/answers` with the profile revision, `thread` record UUID, `question` UUID, `target` requirement UUID, `expected_head` (initially the thread UUID), `rationale` and `decision`. Only the account owning the private inputs can decide, and it must be the decision owner or hold a review role. Use `reject` to decline a proposal or `defer` to keep a question pending. To `accept`, explicitly supply the confirmed `answer` and complete changed `wording`. Check the new draft revision, findings and conflict recheck. Reopen analysis on the current selection after an edit or 100 decisions. Only explicit acceptance resolves a question. New issues still require review.

## Phase 11 specifications and baselines

Use the [workspace conventions](#phase-09-conflict-reports) with a current profile, the eight quality and conflict grants, `requirement_generate` and `srs_generate`. These actions use individual credentials. No chat action grants approval.

1. POST `/specifications` with a conflict selection, proposed `scope` and `goal`, and a different stakeholder's exact subject as `reviewer`. **Naming the reviewer shares this packet with that person.** Select a profile review role and include only evidence suitable for them. No notification is sent. The packet includes draft wording, locations, profile glossary, analysis, obligations, constraints and unresolved questions. Empty sections indicate no matching evidence. English keyword rules can miss interfaces and exceptions.
2. Both participants can GET `/specifications/<record_id>`. Inspect the indexed statements against their sources. The reviewer POSTs `/reviews` with the profile revision, `packet` record ID, exact `digest`, `outcome` (`approve` or `reject`) and `rationale`. Approval requires complete checks and no blocking questions, unresolved placeholders, confirmed conflicts, missing topics or cycles. Generate a new packet after refusal or changes. Both participants can GET `/specifications/<record_id>/review` for the decision and timestamp.
3. The author POSTs `/baselines` with the same packet, digest, profile revision, unique `name` and `approval` review record ID. GET `/baselines/<record_id>` for the exact frozen specification even after a draft edit. Withdrawal removes affected snapshots. Profile changes require fresh authorization and a new packet.

No counterpart receives access to the other account's draft workspace. A reviewer must compare the original evidence and assess unrecognized assumptions manually. The API cannot verify who controls an individual credential.

## Phase 12 stories and criteria

Use the [workspace conventions](#phase-09-conflict-reports), an active profile, all eight quality and conflict grants, `user_story_generate` and `acceptance_criteria_generate`. POST `/stories` with selected members and the proposed `epic`, `feature`, `persona`, `need` and `benefit`. To revise, supply the latest story record UUID as `previous` and the full new selection. Each revision starts in draft.

GET `/stories/<record_id>` for current review status. Each proposed criterion links its source UUID and revision to the corresponding member, including location, exact wording and digest. The actor supplies the Given context, the trigger supplies When and the original obligation supplies Then. Boundary cases additionally identify whether the limit itself is permitted. Exception text stays attached. Interpret keyword-based success and adverse paths as suggestions and inspect every source before accepting them.

POST `/readiness` with `story` (the record UUID), `digest`, `profile_revision` and `rationale`. The owner must have decision or reviewer authority. Missing success or adverse evidence, unresolved placeholders, insufficient trigger or outcome detail and incomplete checks prevent readiness. Correct the parent evidence before regenerating. Clients cannot submit arbitrary criteria or thresholds. A parent edit changes the old result to `review_required`. A new story revision requires a new review even if source revisions are unchanged. Readiness does not approve a parent or create a baseline.
