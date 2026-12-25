# AI Phase 04 — Tool calling

See the [tool catalog, permissions and checks](../TOOLS.md). Start with notebook 03, item routes and observability endpoints.

## Implementation

Register typed read-only tools for arithmetic, time zones, item lookup and listing, health, liveness, readiness and selected metrics. Integrate BMF tool selection into chat. Enforce allowlists, permissions, timeouts and call limits. Persist sanitized invocation results and return a tool summary. Exclude arbitrary command and URL execution.

## Verification

Check 17 × 23, Bangkok time, item 2, an unknown item and all three probes together. Test direct calls, simulated agent selection, denied tools, loop limits and a question requiring no tools.
