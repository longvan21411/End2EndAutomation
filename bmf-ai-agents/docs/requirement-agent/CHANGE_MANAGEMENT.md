# Change management

1. Select an accessible frozen baseline and a proposed revision set. Pin both manifests and compare additions, removals, wording, triggers, ranges, units, exceptions, priorities and acceptance criteria.
2. Normalize only compatible units. Preserve the originals. Flag changed obligations and ambiguous equivalence for review. A change from at most 2 seconds to at most 2000 milliseconds can be equivalent. A change to strictly less than 2 seconds changes the boundary case.
3. Walk the [trace graph](TRACEABILITY.md) in both directions with a visited set, maximum depth, node budget and timeout. Record each affected item once with its paths, owner, review and retest needs. Mark truncated or inaccessible coverage incomplete without disclosing hidden endpoints.
4. Submit a request containing base digest, proposed diff, rationale, risk, open assumptions and impact snapshot. Recheck access and the source head before accepting. Concurrent edits require a fresh comparison and review.
5. Rejection preserves the baseline. Acceptance creates replacement drafts, invalidates affected current evidence and triggers review. Publish only through the [approval process](QUALITY.md). Restoring an older decision creates a new reviewed revision with a reference to the original.

Verify idempotent submission, interrupted traversal, concurrent review, grant withdrawal and recovery after a failed transaction. Historical reports must continue to identify their original inputs.

## Phase 14 operating guide

Use the [workspace conventions](QUALITY.md#phase-09-conflict-reports), the three [trace grants](TRACEABILITY.md#phase-13-operating-guide), `requirement_compare`, `change_impact_analysis` and `change_request_generate`. First create proposed wording revisions through the draft API. POST `/changes` with `baseline`, current `profile_revision`, the complete proposed `members` selection, `risk` and `rationale`. Review omissions carefully because they propose removal from the new set. Default traversal limits are four edges and 128 nodes. Set `depth` up to eight and `nodes` up to 256. Distances start at zero. Inspect all changed fields and paths, including editorial and uncertain comparisons.

POST `/change-decisions` with `change` record UUID, `digest`, `profile_revision`, `outcome` (`accept` or `reject`) and `rationale`. The account must have decision or reviewer authority. Truncated results and competing revisions require fresh analysis before acceptance. Acceptance copies changed members to new revisions and returns a replacement selection. A removal-only request creates fresh revisions of retained members. The old baseline stays available. Submit the replacement through independent specification review. Rejection leaves the proposed drafts intact. Restoring wording requires an explicit draft edit and another review.
