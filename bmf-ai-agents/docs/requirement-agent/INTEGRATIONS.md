# Specialist collaboration

The existing [domain dispatcher](../../../services/ai_agent/agents/domains.py) chooses a single specialist. Phase 19 introduces a separate, explicit [workflow](../MULTI_AGENT.md) for evidence requests. Audit each actual provider and skill before enabling it.

| Candidate | Requested evidence |
|---|---|
| Research | Assigned source revision and cited excerpt |
| Git | Authorized snapshot, path, line range and commit |
| React Node | Component, route or service observations |
| UI/UX | Approved design findings and inspection references |
| C++, C# and .NET | Evidence of implementation constraints |
| API | Interface contract and expected responses |
| Excel | Workbook source locations and validated mappings |
| CI/CD | Authorized existing build and run evidence |
| Reviewer | Independent analysis for a human decision |

## Handoff contract

- Request carries workflow, request and parent IDs, scoped actor, User Agent version, project, requirement version, purpose, specialist, skill, allowed evidence references, deadline, maximum calls and token budget. Pass references only where the recipient can resolve them independently.
- Effective access is the intersection of caller, profile, receiving role, resource and action grants. Check before dispatch, resume and return. Reject cycles and unapproved fan-out. Do not grant repository writes, pipeline execution, live uploads or human approval through delegation.
- Return outcome, observations, citations, gaps, original trace and ledger references. Distinguish unavailable, denied, timed out, partial and complete outcomes without leaking hidden resources. Surface disagreements for human resolution.
- Key retries by parent operation and target revision. Reuse completed evidence only if still authorized and current. Bound concurrency, attempts and elapsed time. Cancel pending children when a parent is cancelled. Do not duplicate usage during aggregation.
- Exercise Git, React Node and UI/UX with authorized disposable inputs. Record unavailable optional roles explicitly. No dependency on live screenshot interpretation.

## Phase 19 operation

POST `/api/ai-agent/agents/<identifier>/requirements/handoffs` with an `Idempotency-Key` as a decision owner or approved reviewer for a draft you own. Use the current profile revision, one source pin with requirement ID and revision, `purpose` set to `implementation_review`, boolean `approved` set to true, a timezone-aware deadline within five minutes and one to five distinct role requests. Each task supplies only role, immutable evidence key and digest. Refer to the [typed schemas](../../../services/ai_agent/agents/requirement_handoffs.py) and [synthetic example](../../../tests/test_requirement_handoffs.py).

The synchronous operation requires all traceability grants. It processes one request at a time with no child queue, nested tasks, live model calls, writes to external systems or approvals. The only new durable state is a private receipt and its pin. Revocation stops pending reads. Reuse the identical key and payload on retry. Delivery rechecks the caller, profile, User Agent configuration, revision and successful evidence. Start a new review after expiry or to refresh partial outcomes. A disagreement requires human resolution.

| Role | Required grant | Evidence |
|---|---|---|
| git | git_file_read | Assigned commit, permitted path and up to 200 lines |
| react_express | web_review and Git file read | Reviewed behavior for a pinned JS or TS source |
| ui_ux | ui_review | Approved design observation |

For React Node and UI/UX, provision the existing [artifact inventory](TRACEABILITY.md#phase-13-operating-guide) and a JSON array of approved `Observation` records in `AI_REQUIREMENT_OBSERVATIONS`. Default empty. Bind each to the exact subject, project, draft pin, artifact key and digest. Include expiry, trace ID, observation and conclusion. Only supply shareable text. Original usage IDs, if any, must match the caller, project, role and request in the ledger. These adapters retrieve existing specialist observations. They do not start fresh analyses. Missing or duplicate observations cannot establish a conclusion. Assigned optional roles without an adapter return unavailable. Remove grants or inventory to disable delivery.
