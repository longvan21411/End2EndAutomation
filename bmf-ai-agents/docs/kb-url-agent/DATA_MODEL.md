# Data model proposal

Use [existing storage](../../../services/ai_agent/storage/) and its migration runner. Recheck the migration head at implementation. Names below are proposals. No migration is included.

## Existing persistence

- ai_principals supplies owner identity. ai_documents holds source, digest, status, revision and chunk metadata. Preserve original bytes under AI_ORIGINALS_DIR and existing embedding and Chroma identifiers. Do not assume full page text lives in PostgreSQL.
- ai_research_collections, ai_research_members and ai_research_assignments store private membership, document pins and agent configuration. ai_sessions.research_corpus detects changes.
- ai_research_url_previews is an expiring owner slot. ai_research_sync is keyed by document. Keep these authorities for confirmation and due work.

## Phase 03 implementation

Migration 061 stores one strict public URL spelling in url for single mode. Only active, saved rows are listed. Archive timestamps hide settings while preserving document references. The panel must show saved settings separately from indexed knowledge, confirm archival and offer reload on stale edits. The current owner and document composite key excludes other principals and repository documents. Add new settings and provider constraints only with the corresponding capability.

## Additions by phase

| Relation | Fields and invariants |
|---|---|
| 03 ai_kb_url_sources | UUID primary key, owner FK, name, provider, submitted safe URL, validated canonical URL, mode, bounded settings, enabled flag, positive config revision, creation/update/archive timestamps. Unique active owner/provider/canonical URL. Use owner and source UUID ordering for the existing UUID cursor. |
| 03 ai_kb_url_pages | Source FK, canonical page URL, original citation URL, nullable document FK and expected revision, access state, last successful check. Unique source/page. Single mode has one root. Validate same-owner references in every write. Preserve withdrawn state when a document disappears. |
| 07 preview binding | Extend the owner slot with a purpose defaulting to legacy, source ID, configuration revision and provider scope. Bind the generated preview ID as part of the tuple, never as a standalone foreign key. Invalidate on supersession, edit, expiry or archive. Never store bearer credentials. |
| 10 ai_kb_url_jobs | UUID, source and owner, captured config revision, operation, request key and request digest, state, stage, counts, attempt, lease expiry, cancellation flag, safe error code, timestamps. Unique owner/request key and one active mutation per source. Index pending leases. |
| 10 job events | Job FK, monotonic sequence, time, stage, counters and safe outcome. Unique job/sequence. Limit retention by deployment policy. |
| 13 crawl work | Job, canonical URL, depth, parent and state. Unique job/URL. Persist budgets and visited set across retries. |
| 15 revision ledger | Page, document identity and revision, content digest, retrieval time, parser version, outcome and retirement time. Append only change metadata. No guarantee of historical bytes after existing cleanup. |
| 16 schedule settings | Requested interval and opt-in on source. Use ai_research_sync for document due times. Reject conflicting automatic policies on shared targets. |

## Write and recovery rules

1. Scope reads by principal. Lock source and check revision before enqueue and again before publishing. Avoid holding new SQL transactions across network waits. Coordinate with existing document locks in a consistent order.
2. Stage through documents.index. Verify ready revision, original checksum and vector count before making a page eligible. SQL and Chroma have separate failure modes. Reconcile partial writes through existing cleanup and reconcile_documents. Never expose an incomplete revision.
3. A matching digest alone does not establish permission or citation identity. Reuse only with equivalent provenance and access. If the existing duplicate returns a different origin, report a conflict and preserve both source identities without a second publication. Reject incompatible access scopes. The existing active owner/hash index prevents a second private document for identical bytes.
4. Editing a URL or provider requires a new source identity once indexed. Archiving cancels work, disables refresh and withdraws its links. Preserve separately owned or independently referenced documents. Explain retained personal copies. Use existing authorized document removal for exclusive managed content. Recheck all references before cleanup.
5. Test additive migration on empty and populated disposable stores. Do not infer ownership from hostnames or automatically enroll historical documents. Restore a matched SQL, originals and Chroma snapshot on rollback. Disable new writers first and verify legacy retrieval after restore.

## Compatibility and concurrency gates

- The observed head is 060. The migration runner sorts SQL filenames and records the filename in ai_migrations. Append uniquely ordered files, never edit applied migrations. Exercise first install, upgrade from populated 060, second no-op run and the separate checkpoint migration path. Check legacy preview rows, assignments, citations, hashes and schedules. An old binary cannot enforce a new preview purpose. Drain workers, invalidate managed previews and disable managed reads before fallback. Restore the matched pre-upgrade snapshot when rolling back incompatible readers.
- ai_chunks stores excerpts, locators and vector IDs by document revision. Keep document UUID, revision and chunk ordinal as retrieval identity. Bind each page to the same owner's knowledge document. Enforce that relationship with a compatible composite key or a locked, tested owner check. Never let a page row turn a repository document into private knowledge.
- Enforce a single active managing source for a page per owner across root and child URLs. On overlaps report the existing mapping without reparenting it. For identical bytes at a different URL, record a duplicate outcome without publishing another citation. Only permit aliases after an approved schema can carry page identity through membership, retrieval, history and revocation. Until then leave conflicting pages unindexed and recheck them on explicit refresh.
- The database connection defaults to autocommit. Use explicit short transactions for settings and job claims. Existing document locks are session advisory locks. Coordinate sync lock before document lock, keep source row transactions out of network waits and release connections on every exit. Revalidate the lease, preview, policy and expected revision before activation. If indexing commits before the page or job update, hide the incomplete managed result and reconcile owner, origin, expected revision and digest before finalizing or cleaning up. Do not blindly reconsume a spent preview.
- Default to no automatic content replacement. A document without a managed ownership record must not be silently adopted, removed or rescheduled. Preserve existing personal retention and explicit deletion flows. Keep an ineligible management record through withdrawal so unlinking cannot expose blocked content via generic document search.

## Single-page activation and HTML extraction

Migration 062 records a preview purpose and source revision, plus a managed source ID on documents. Application requests set approved directories on their own SQL connection. The visibility predicate denies managed rows without a current root, linked ready page and matching revision. Legacy document writes cannot adopt a managed ID. An archive retains document storage but withdraws the page. The same URL cannot replace a retained document via another source.

The isolated parser records html-2, block number, heading path and preformatted state in HTML chunk locators. Keep the embedding version independent. The preview checksum includes the parser version. To migrate old extraction, use Refresh and confirm the reindex decision. No automatic rewrite or change to collection pins occurs. Only static HTML text is supported. Navigation, hidden regions and scripts are dropped without executing markup. Complex layouts and JavaScript-generated content may require a separately supplied document.

## Website inventories (069)

The discovery job ID identifies an immutable completed inventory. Each job stores its scope, policy fingerprint and limits. Inventory positions are unique per URL within the run. Owner and source composite keys bind expiring selections to discovery. Confirmation copies only selected rows into a separate job. The queued paused stage retains the active owner slot. Each claim reserves up to 2 MiB before a read, refunds unused bytes on success and commits one outcome. A database host clock and session lock coordinate workers. Publication binds sibling citations to the importing job and current approved roots. Disable new intake and drain or cancel all active website jobs before rolling back readers.

## Policy and website schedules (070–071)

The deployment policy generation changes in the same transaction as public access decisions. A request's generation must still match for managed output. Rules retain requester identity, decisions retain reviewer identity and an idempotent receipt. Environment roots and exact index URLs bound delegated authority.

Each optional website schedule binds a complete job, generation, interval and two independent publication permissions. A source revision change disables the schedule. A unique occurrence and an owner job slot serialize dispatch. Scheduled discovery records page hashes and observations. Only a successful complete run can advance the comparable baseline. A separate confirmed removal job can mark an existing page withdrawn through the normal revision trigger. Original files and independent copies remain in place.
