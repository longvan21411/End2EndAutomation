# KB URL Agent implementation plan

Proposed System Agent role `kb_url`. Use [commands](MASTER_PROMPT.md) and [status](IMPLEMENTATION_STATUS.md). No phase is implied by another agent's numbering or completion.

## Design references

- [User requirements and coverage](REQUIREMENTS.md) and [preliminary audit](AUDIT.md)
- [Architecture and five flows](ARCHITECTURE.md), [data model](DATA_MODEL.md) and [API contract](API_DESIGN.md)
- [Security boundaries](SECURITY.md) and [test and release gates](EVALUATION.md)

## Ordered guides

Each phase requires all earlier gates. Read the corresponding design references before changing shared paths. Every row summarizes an observable outcome. Both the summary and all additional acceptance checks in the linked guide are required.

| Phase | Milestone | Exit condition |
|---|---|---|
| [01 · Existing Implementation Audit](phases/01-existing-implementation-audit.md) | Foundation | Every inventory row has evidence, a reuse decision and an assigned phase. Resolve blocking baseline failures or stop. |
| [02 · System Agent Registration](phases/02-system-agent-registration.md) | Foundation | Exactly one system entry appears and no new selectable assistant or executable chat grant appears. |
| [03 · Database and Data Model](phases/03-database-and-data-model.md) | Foundation | Both records survive restart and an archive leaves shared document references intact. |
| [04 · URL Management API](phases/04-url-management-api.md) | Foundation | All CRUD paths enforce ownership and the transport spy observes zero fetches. |
| [05 · URL Management UI](phases/05-url-management-ui.md) | Foundation | Each URL round-trips independently and disabled actions trigger no request. |
| [06 · Security and Access Control](phases/06-security-and-access-control.md) | Foundation | Denied operations perform no outbound read and disclose no credentials or private content. |
| [07 · URL Content Acquisition](phases/07-url-content-acquisition.md) | Acquisition | Only confirmed current content is imported and no linked page is fetched. |
| [08 · Content Extraction and Cleaning](phases/08-content-extraction-and-cleaning.md) | Acquisition | Expected passages survive, excluded material is absent and no resource is executed or fetched. |
| [09 · Knowledge Processing and Storage](phases/09-knowledge-processing-and-storage.md) | Acquisition | No partial results leak and the same eligible revision and citation survive restart. |
| [10 · Import Execution and Monitoring](phases/10-import-execution-and-monitoring.md) | Acquisition | At most one revision is published per authorized intent and every job reaches an explained state after recovery. |
| [11 · Research Agent Integration](phases/11-research-agent-integration.md) | Consumption | All supported fixture answers cite the correct URL and unsupported questions claim no source. |
| [12 · Knowledge Assignment and Sharing](phases/12-knowledge-assignment-and-sharing.md) | Consumption | Only the assigned eligible profile retrieves the source and revocation blocks further disclosure including stale sessions. |
| [13 · Website Crawling](phases/13-website-crawling.md) | Advanced sources | No request escapes the confirmed boundary or budget and successful child citations retain their own URLs. |
| [14 · Authentication and Enterprise Sources](phases/14-authentication-and-enterprise-sources.md) | Advanced sources | Every enabled connector passes isolation and redaction checks. Record missing live evidence for Phase 18. |
| [15 · Versioning and Duplicate Detection](phases/15-versioning-and-duplicate-detection.md) | Advanced sources | Unchanged content creates no revision. A real change creates one revision and old pins cannot silently follow it. |
| [16 · Automatic Synchronization](phases/16-automatic-synchronization.md) | Advanced sources | One effective update occurs per due revision, denied content is inaccessible and disabled replacement leaves bytes unchanged. |
| [17 · Evaluation and Regression Testing](phases/17-evaluation-and-regression-testing.md) | Release | Deterministic cases pass, observed metrics meet recorded budgets and no required regression remains unresolved. |
| [18 · Production Readiness](phases/18-production-readiness.md) | Release | Every required live gate has current evidence, rollback works and the operations owner accepts the runbook. Otherwise report blocked. |

## Cross-phase gates

| First required | Gate that later phases must preserve |
|---|---|
| 02 | Prove the management-only role cannot be assigned as a workflow skill. |
| 03–06 | Use additive migrations and ownership checks. Keep unmanaged documents separate. Verify denied requests before enabling network actions. |
| 07 | Bind the preview purpose across both APIs, enforce all read-path restrictions and prevent uncontrolled legacy sync enrollment. Test archive and withdrawal immediately. |
| 08–10 | Preserve extraction provenance and recover from partial activation. Introduce durable jobs only after synchronous import is safe. |
| 11–12 | Verify original citations and current admin-scoped assignments without widening personal access. |
| 13–16 | Repeat the security, publication and recovery checks for each new acquisition path. Reject ambiguous duplicate origins. |
| 17–18 | Reproduce focused tests, full regression, populated upgrade and authorized live checks separately. |

## Sequencing decisions

- Apply authentication and isolation from the first change. Phases 04–05 save settings only. Phase 06 gates network operations.
- Phase 07 uses existing synchronous processing. Phases 08–09 qualify extraction and persistence. Phase 10 introduces background work on the new API only.
- Phase 12 is the single-page MVP. Use existing duplicate safeguards and manual refresh from first import. Phase 15 adds version history and explicit cross-origin conflict handling.
- Phase 16 extends existing sync. Phase 17 measures fixture behavior. Phase 18 requires live evidence and operational recovery before release.
