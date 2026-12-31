# Lifecycle traceability

```mermaid
flowchart LR
    B[Business goal] --> S[System requirement]
    S --> R[Software revision]
    R --> C[Component]
    C --> D[Design revision]
    D --> F[File and symbol]
    F --> G[Commit]
    G --> A[Build artifact]
    R --> T[Test case revision]
    T --> X[Test execution]
    A --> X
    X --> I[Defect]
    A --> L[Release]
    I --> L
```

This is a proposed traversal pattern. A diagram edge is never evidence by itself. Preserve actual native direction and expose reverse traversal using the same authorized edge. A defect may be absent and a release may have several builds.

## Pin and decision contract

Use [Requirement links](../requirement-agent/TRACEABILITY.md) and native Git, case and run identifiers. A pin contains kind, scoped ID, revision or commit, digest and locator. Runs additionally require environment, build, observed time and expiry. Record a relation, rationale, proposing actor, reviewer, decision and timestamp. Require both endpoints to be visible and current. Inferred links remain proposed. A change to either pin makes the link stale for current claims. Keep historical views explicit and recheck visibility.

## Coverage

Freeze a visible approved baseline and a selected build. Count distinct member revisions once each. Report numerators and denominator alongside any ratio. If any required member cannot be authorized, withhold full-baseline totals. A permitted subset must be explicitly labeled. A zero denominator is unavailable.

- Implementation coverage requires a confirmed path from a member to an exact code pin included in the build. Static coverage alone cannot prove conformity.
- Test design coverage requires at least one confirmed current case. Test execution coverage requires a matching run for a confirmed case.
- Verified coverage requires the defined acceptance case set, all required cases passing for the selected environment and build, current evidence and no outstanding blocking failure. Missing, expired, contradictory or unreviewed evidence cannot count as a pass.
- Traverse with visited pins and explicit depth and result limits. Show truncation and excluded stale links. Never turn partial evidence into a complete coverage claim.

Example fixture with three visible requirements has two implementation paths, two case links and one current pass. A duplicate pass for the same case does not raise the numerator. The second run belongs to the previous build. Display 2/3 implementation, 2/3 design and 1/3 verified. Removing the visible baseline grant must remove all three ratios. Export only freshly authorized pins with filter, timestamp, build, definition version and digest.
