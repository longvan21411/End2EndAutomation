# UI/UX compatibility audit

2026-12-29 · 07642d7 plus pending sidebar and Flask requests label edits. Phase 01 changed documentation only.

## Chat trace

[Routes](../../../services/ai_agent/routes.py) resolve the authenticated subject and [profile](../../../services/ai_agent/agents/registry.py). In [test_all_domains](../../../tests/test_ai_domains.py), General can review React. The [planner](../../../services/ai_agent/agents/system/planner.py) selects one eligible [specialist](../../../services/ai_agent/agents/domains.py). [LangGraph](../../../services/ai_agent/workflows/graph.py) checks the assigned step and budget, executes the review via the existing BMF adapter, then reviews and composes the response. PostgreSQL checkpoints retain durable step IDs. [Metering](../../../services/ai_agent/storage/meter.py) attributes the provider row to that workflow and role. [Chat storage](../../../services/ai_agent/storage/chat.py) keeps the saved turn. Replaying its request key returns the saved result without a second model charge.

In test_project_evidence_required, Bob cannot open Alice's restricted project session (403). No plan, checkpoint, model call, usage or answer is created for that request. Within an allowed assistant, absent specialist grants exclude the role from selection and direct dispatch fails. Ordinary fallback routing remains possible. Project-only retrieval cannot substitute general advice for missing evidence.

## Compatibility matrix

| Boundary and evidence | Current owner and available behavior | Gap, risk and rollback boundary |
|---|---|---|
| [Contracts](../../../services/ai_agent/agents/contracts.py), [skill registry](../../../services/ai_agent/agents/skills.py), [chat tests](../../../tests/test_ai_chat.py) | Operators grant roles to project profiles. Six workflow roles plus seven specialists. General has those seven review skills. CFW and FLeaT have none. | No UI/UX dispatch or default grant. Revoke new assignments before removing handlers. Preserve historical names and profile hashes. |
| [Knowledge](../../../services/ai_agent/rag/official.py), [document tests](../../../tests/test_ai_official.py) | Account owns approved documents and active versions. PostgreSQL tracks provenance, Chroma indexes excerpts. | Need design scope, rights and section policy. Fail closed on stale or revoked access. Retire versions before purging vectors. |
| [Git snapshots](../../../services/ai_agent/git/snapshots.py), [React analysis](../../../services/ai_agent/agents/react_analysis.py) | Project grants constrain repository, revision and files. JSX checks inspect source. | No computed layout or design inventory. Never execute repository code for discovery. Invalidate derived profiles on revocation. |
| [Browser](../react-node-agent/BROWSER_DEBUG.md), [tests](../../../tests/test_ai_browser.py) | Operator approves pinned disposable builds. Worker owns leases and temporary resources. | Chat scenario only. Untrusted destinations and sensitive pixels require separate inspection and artifact controls. Disable targets, drain leases and clean up. |
| [BMF](../BMF.md), [review tests](../../../tests/test_ai_domains.py) | Existing invocation owns provider usage. | No demonstrated protected screenshot transfer or vision review. Leave external media processing off. |
| [Git actions](../../../services/ai_agent/git/actions.py), [suite tests](../../../tests/test_ai_suites.py) | Approver controls eligible repository effects. Private staging supports a narrow reply patch. | General design changes unsupported. Prevent stale approval and duplicate effects. Reconcile by operation ID before rollback. |
| [System detail](../../../web/src/system-detail.tsx), [workspace tests](../../../web/tests/workspace.spec.ts) | Agent Management reads registered roles. Chat selects User Agents. | No design workspace. Keep new views gated and preserve activity details despite hidden navigation. |
| [Evaluation](../../../services/ai_agent/git/evaluation.py), [release tests](../../../tests/test_web_release.py) | Operators own frozen suite results. | No independent design benchmark. Keep suites separate. [Git](../git-agent/IMPLEMENTATION_STATUS.md) and [React](../react-node-agent/IMPLEMENTATION_STATUS.md) remain at 16/17 due to image gates and, for React, live evidence. No production approval. |

[Existing migrations](../../../services/ai_agent/storage/migrations) 027–031 track official sources, project profiles, jobs, lessons and observations. No baseline schema change. Test populated upgrades and restore before expanding storage.

## Phase 02 regression checklist

- Compare General, CFW and FLeaT configuration hashes and selector entries. Verify new system metadata, separate grants and disabled profiles.
- Exercise mixed React/Git prompts and explicit critique. Check denial at dispatch and ensure no browser or tool calls.
- Compare provider call count, workflow ID, ledger and saved answer after replay. Recheck pinned older profiles and PostgreSQL upgrade tests.
