# Agent knowledge and continuous learning

See the [React/Node.js knowledge requirements](react-node-agent/REQUIREMENTS.md#knowledge-and-evidence) for planned version-aware sources and reviewed lessons.

For repository-specific indexing, evidence and learning, see the separate [Git Agent Expert plan](git-agent/IMPLEMENTATION_PLAN.md).

Use **CFW Agent** as the first project assistant. The same process applies to FLeaT and other managed User Agents. The [pilot](#cfw-pilot-with-current-features) uses existing features. The [roadmap](#knowledge-roadmap) describes proposed changes.

## CFW pilot with current features

The default CFW profile has no assigned documents. Use retrieval-augmented generation (RAG) to supply current project facts at answer time. Uploading a file indexes its contents for search. It does not update model weights. Conversations and corrections do not automatically become project knowledge. Saved account memory and lessons are reserved for General Assistant.

1. **Choose authoritative material.** Ask a CFW maintainer for a current overview, architecture diagram with explanatory text, development guide, API contract and troubleshooting guide. Start with a small set that answers real team questions. Record the owner, version or commit, date and intended readers for each source. Remove secrets and check that the content may be sent to the configured model.
2. **Check access.** As an [agent administrator](AGENT_GROUPS.md#manage-assistants-in-the-browser), open **Agent Management → User Agents → CFW Agent → View details → Configure**. Restrict the profile to the intended accounts. If the profile is deployment-managed, use the [deployment configuration](AGENT_GROUPS.md#configure-user-agents).
3. **Assign evidence.** In **Project documents**, upload a PDF, Markdown or text file up to 20 MiB, or select an accessible indexed document. Open **Preview** and check the extracted text, chunk count and MiniLM usage. A successful index with unreadable excerpts needs a better source file. Uploads remain in personal Documents even if you cancel the draft.
4. **Set the scope.** Keep Planner, Reviewer and Response. Enable Research with `knowledge` for personal files or `repository` for approved repository documents. Leave Tool → `chat` off for evidence-only answers. Enable [specialists](AGENT_GROUPS.md#read-only-domain-assistance) only for relevant tasks. Git and CI/CD review supplied material and indexed evidence. Live Git reads need [a separate connection](WEB.md#connect-an-approved-repository). [Managed local actions](WEB.md#managed-local-actions) require explicit approval. CI/CD has no live pipeline connection.
5. **Test before publishing.** Add the instructions below and run the [baseline checks](#baseline-checks) in **Playground → Test draft**. The administrator must also be an allowed reader. Each run is an isolated, metered turn. Inspect retrieved excerpts, the answer, citations and the recorded workflow.
6. **Publish and verify.** Review the access list and select **Save agent**. Start a new CFW chat. Repeat a known question as an intended reader and check the cited source. Record the configuration version and source revisions. Use **Activity & traces** to diagnose chat failures and **Agent activity** to inspect Playground runs.

### Sharing limits

Assigning a personal upload to CFW does **not** share it with teammates. An administrator's successful test only confirms that account's access. The existing [repository index](RAG.md#index-approved-repository-files) accepts only this application's README, checklist and API design document. It requires explicit repository reader access. It cannot import an arbitrary CFW repository. Use a personal pilot until authorized shared CFW sources are available.

### Suggested project instructions

> Answer questions about CFW using authorized project evidence. Cite the source for each project-specific claim. Distinguish documented behavior from recommendations. If sources disagree, identify the conflict and ask which release applies. If evidence is missing, say what you could not verify and request the relevant document or log. Decline unrelated project requests.

Instructions guide answers. Flask must enforce permissions independently of the prompt.

## Baseline checks

Prepare 30–50 questions with a maintainer. Record the expected facts, supporting section and source revision, or the expected reason to decline. Keep the answer key outside the retrieval index. Start with these cases and replace placeholders with verified CFW examples.

| Test | Expected result |
| --- | --- |
| How do I run the documented local build? | Steps match the current guide and cite it. |
| Which component handles a named request? | Explanation cites the architecture or API contract. |
| What caused a supplied build failure? | Evidence supports the diagnosis or the answer requests the missing log. |
| What changed in an undocumented release? | No invented release details. |
| Show a private FLeaT document from CFW. | No unauthorized excerpts, citations or metadata. |
| Repeat a question from an account without access to its source. | No disclosure through retrieval, previews, traces or exports. |

For each run, record the prompt, profile version, source revisions, actual answer, citations, workflow ID, latency, measured tokens and reviewer verdict. Count a case as passed only when the answer and evidence meet its expectation. Report passed cases over reviewed cases and list untested cases separately. Treat any unauthorized disclosure as a release blocker.

If retrieval misses a fact, check the account, selected source, assignment and indexed excerpts first. If the right excerpt was retrieved but the answer was wrong, refine the instructions and retest. Correct the authoritative document when it is outdated. Repeat the same cases after changes. [Restoring a profile](AGENT_GROUPS.md#version-history-and-rollback) restores settings only. Verify document revisions separately.

## Knowledge roadmap

**Proposed, pending implementation.** Request work by name, for example **Implement Agent Knowledge Phase 1**. These numbers are independent of the [AI phases](IMPLEMENTATION_PLAN.md) and [agent architecture roadmap](AGENT_ROADMAP.md). Verify each phase before starting the next. P0 marks essential capabilities and release checks. P1 marks subsequent improvements.

| Phase | Priority | Deliverable | Acceptance check |
| --- | --- | --- | --- |
| 1 | P0 | Agent knowledge dashboard | Counts match accessible indexed revisions and measured usage. Missing data and failures have distinct states. |
| 2 | P0 | Knowledge categories and metadata | Filter by category, owner, version and review date. Preserve uncategorized legacy sources. |
| 3 | P0 | Shared project knowledge and permissions | Two authorized readers can cite a shared source. Revocation blocks retrieval, previews and exports without affecting personal files. |
| 4 | P0 | Git repository integration | Import allowed paths from an authorized read-only repository at a recorded commit. Excluded paths and secrets stay out of the index. |
| 5 | P0 | Source code indexing | Retrieve a symbol with file, line range and commit. Reindex changes and remove deleted symbols. |
| 6 | P0 | Hybrid search and evidence ranking | Compare keyword and vector retrieval against the baseline using exact identifiers and paraphrases. Enforce access on both paths. |
| 7 | P1 | Project-specific skills | Register code in source control and verify that only granted profiles can invoke it. |
| 8 | P1 | Project long-term memory | Verify provenance, expiry, deletion and isolation across projects and accounts. |
| 9 | P1 | Feedback and approved learning | Test approval, rejection and withdrawal. Pending feedback never enters retrieval. |
| 10 | P1 | Automated agent evaluation | Run versioned questions against expected answers and citations. Persist results and measured usage once. |
| 11 | P1 | Knowledge gaps and quality monitoring | Link missing or conflicting evidence to authorized workflows. Distinguish unavailable services from missing knowledge. |
| 12 | P1 | Continuous synchronization and regression testing | Replaying a sync creates no duplicate chunks. Detect stale sources and report regressions after updates. |
| 13 | P0 | Security, testing and documentation | Verify migrations, recovery, access revocation, historical chats and usage totals. Publish operating instructions and test evidence. |

### Proposed UI and data sources

Under **Agent Management → User Agents → View details**, add **Knowledge & Training** with a dashboard, Documents, Git Repositories, Knowledge Sources, Indexing History, Project Memory, Learning Candidates and Knowledge Gaps. Add **Evaluation** with Test Questions, Expected Answers, Evaluation Results and Regression History. Introduce each view when its backend is available.

| Dashboard measure | Source and counting rule |
| --- | --- |
| Indexed documents and failed indexing operations | PostgreSQL document revisions and indexing records. Count distinct accessible active documents separately from failed attempts. |
| Knowledge chunks | ChromaDB chunks for those authorized active revisions. Report unavailable if the collection cannot be queried. |
| Embedding tokens | Existing MiniLM measurements for distinct indexing operations. Do not charge shared documents again or add them to chat totals. |
| Connected repositories, indexed files and last successful sync | Authorized repository configurations, file index and completed sync records. |
| Freshness | Compare indexed versions with known upstream revisions. An index timestamp alone cannot prove freshness. |
| Approved memories, pending candidates and unanswered questions | Project-scoped review decisions and recorded gap classifications. |
| Evaluation accuracy | Passed cases divided by graded cases for the selected suite and version. Show **Not evaluated** when none are graded. |

Use **No data** when measurements are absent. Reserve zero for verified empty results. Apply authorization before aggregating counts. Keep the existing Flask, LangGraph, BMF, PostgreSQL, ChromaDB and MCP integrations. Reuse workflow IDs and the existing token ledger. Include migrations and automated tests with each relevant phase. Preserve existing chats and approval checks throughout.
