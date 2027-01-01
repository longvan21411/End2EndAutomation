# Git Agent Expert implementation plan

Use **Continue Git Agent implementation** for the next pending phase. See the [short prompts](MASTER_PROMPT.md), [status register](IMPLEMENTATION_STATUS.md), [requirements](REQUIREMENTS.md) and [architecture](ARCHITECTURE.md). This numbering is independent of the [AI phases](../IMPLEMENTATION_PLAN.md), [agent roadmap](../AGENT_ROADMAP.md) and [Agent Knowledge roadmap](../AGENT_KNOWLEDGE.md).

Work in numeric order. Each phase requires verified predecessors. P0 denotes foundations and release checks, P1 advanced analysis and operations, P2 optional deployment of approved writes. Implement and test the write controls even when deployment remains read-only. Priority does not change verification order.

| Guide | Priority | Acceptance outcome |
|---|---|---|
| [01 · Architecture, contracts and skill registry](phases/01.md) | P0 | Replay an older General session and a restricted project session. Test unknown skills, mismatched roles, invalid patches, disabled grants, timeout and partial results. Verify GitLab CI still routes correctly and a second specialist can use the contract without Git fields. |
| [02 · Git Agent dashboard and skill configuration](phases/02.md) | P0 | Exercise admin save, reload, stale edit, restore and non-admin direct API denial. Check keyboard navigation, narrow screens, empty usage and API failure. Switch accounts and confirm stale details clear. |
| [03 · Git knowledge management and document indexing](phases/03.md) | P0 | Index two conflicting project policies in isolated tests. Verify each account cites only its permitted revision. Test duplicate import, revocation, absent model, malformed PDF and unavailable vector storage. |
| [04 · Repository connections, authentication and permissions](phases/04.md) | P0 | Exercise provider contract tests, authorized connection, invalid credentials, blocked host or redirect, duplicate locator, local escape, cross-project ID substitution and revoked access. Check logs and responses for secret exposure. |
| [05 · Read-only browsing and file retrieval](phases/05.md) | P0 | Use a disposable repository with nested paths, binary and oversized files, a symlink, ignored sensitive files and staged and unstaged changes. Test traversal, invalid refs, pagination, permission changes and remote-only status. |
| [06 · Branch, commit, tag and history analysis](phases/06.md) | P0 | Build known commits with a merge, rename, annotated tag, moved branch and restricted path. Compare returned order, parent IDs, blame lines and release boundaries with fixture history. Exercise missing and shallow history. |
| [07 · Source parsing and intelligent indexing](phases/07.md) | P0 | Index Python, TypeScript and C# fixtures including malformed syntax, duplicate content, unsupported files and sensitive configuration. Interrupt vector writes, restart and repeat the same job. Verify counts, locators and actual embedding accounting. |
| [08 · Hybrid code search and evidence-based answers](phases/08.md) | P0 | Test exact identifiers, paraphrases, repeated symbol names in two projects, stale vectors, revoked grants, hostile file instructions and unavailable ChromaDB. Check expected sources against a fixed query set. |
| [09 · Branch comparison and diff analysis](phases/09.md) | P1 | Compare divergent, identical and unrelated histories. Include conflicting edits, rename, deletion, binary and large patch cases. Verify changing a branch mid-run cannot mix snapshots. |
| [10 · Pull request analysis and automated review](phases/10.md) | P1 | Review a known defect and a clean change. Test unavailable checks, outdated heads, inaccessible forks, hostile descriptions, pagination and provider throttling. Assert no comment or mutation API is invoked. |
| [11 · Dependency analysis and change impact](phases/11.md) | P1 | Test a cyclic graph, renamed module, shared library, disconnected package, dynamic import and forbidden subtree. Compare reported consumers and suggested tests with known fixture edges. |
| [12 · Automatic synchronization and freshness](phases/12.md) | P1 | Exercise overlapping triggers, unchanged content, deleted branches, force-updated history, interrupted publication, provider outage and revocation during sync. Verify unchanged chunks avoid redundant embeddings where reusable. |
| [13 · Project memory and approved learning](phases/13.md) | P1 | Test rejection, unauthorized approval, failed evaluation, duplicate approval, conflicting policy and revocation. Use a focused deterministic regression suite now and connect the full Phase 14 evaluator later. |
| [14 · Git Playground and automated evaluation](phases/14.md) | P1 | Check category counts, known pass/fail outcomes, missing citations, zero denominators, skipped cases, reruns and restricted reports. Verify Playground cannot write, schedule or publish. Reconcile calls with global usage once. |
| [15 · Monitoring and dashboard integration](phases/15.md) | P0 | Trace success, timeout, denial, partial result, retry and Playground workflows across all seven views. Compare distinct attempts, calls, tokens and timestamps against persisted records. Exercise refresh, disconnect and export as two users. |
| [16 · Human-approved Git write operations](phases/16.md) | P2 | For every operation use disposable repositories to test approval, rejection, expiry, altered payload, changed head or index, revoked rights, protected branch, duplicate resume, concurrency and lost provider response. Verify blocked destructive actions remain unavailable. |
| [17 · Security, regression and release documentation](phases/17.md) | P0 | Record suite versions, commands, pass/fail/skip counts, measured accuracy and safety results. Update API, schema, setup, credential rotation, monitoring, incident recovery and operator documentation. Identify disabled or unverified providers. |

## Verification sequence

- **01–03** establish shared contracts, administration and scoped document evidence.
- **04–08** establish permitted live reads and revision-specific search.
- **09–12** build change analysis and keep its evidence current.
- **13–15** verify lesson publication, evaluation and operational reporting. Instrument each earlier phase as it ships.
- **16–17** verify approval enforcement in isolation before final release checks.

Each guide defines its own checks in addition to the [shared verification rules](MASTER_PROMPT.md#implementation-rules). Record evidence before moving on.
