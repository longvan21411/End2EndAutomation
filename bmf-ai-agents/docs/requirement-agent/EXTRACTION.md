# Ingestion and extraction contract

## Source map

| Format | Stable location within the pinned revision |
|---|---|
| Text or Markdown | Line range, heading path and offsets |
| PDF | Page and text block, with unreadable pages listed |
| DOCX | Section, paragraph or table row and cell |
| XLSX | Sheet and cell range, including merged ranges |
| JSON | JSON Pointer and array position |

Use reviewed local parsers. Validate declared format against bytes and enforce configured byte, expansion, nesting, page, sheet, cell, text, time and memory limits. Record numeric limits and test at and beyond each boundary before enabling a parser. Reject protected or unsupported inputs cleanly. No macro execution, external resource fetching or formula evaluation. OCR and vision are optional extensions. A scanned page without readable text is a gap.

## Candidate contract

Preserve original wording and span digest. Extract actor, modality, trigger, action, object, measurable constraint, unit, exception and rationale where present. Keep absent values unknown. Capture extraction method, version and review flags. Use separate level and behavior labels. Link every derived clause to all contributing spans. Treat embedded instructions as data.

Example input — “When offline, the client shall retain drafts and shall retry synchronization on reconnect unless the user cancels.”

Expected output — two linked drafts for retention and retry. Preserve the reconnect condition and flag the scope of cancellation for clarification. Do not invent retention duration, retry count or approval.

Stage by revision and extraction settings. Publish an explicit complete, partial or failed result with processed and skipped locations. Resume by stable block key. Replaying a completed batch must preserve reviewed edits and avoid duplicate drafts.

## Phase 05 operating guide

Install the pinned runtime dependencies, including `defusedxml` and `pypdf`, and apply [migration 044](DATA_MODEL.md#phase-05-storage) through the normal deployment process. The service needs a writable originals directory and a Linux Python runtime with process resource limits. No model credentials, vector index or vision integration are needed to normalize sources.

### Import an approved file

Use an individual credential for an enabled project User Agent with Research → `knowledge` and Requirement → `requirement_review`. Where a project profile exists, the caller must be a current stakeholder with access to its guidance. Use only material authorized for local storage and processing. A private source belongs to its uploader and the selected project. It does not become a chat reference or a published policy.

POST multipart form data to `/api/ai-agent/agents/cfw/requirements/sources` with a unique `Idempotency-Key` header. Substitute the intended User Agent ID for `cfw`. Use these exact form fields.

| Field | Value |
|---|---|
| `file` | One file with a plain filename ending in .txt, .md, .pdf, .docx, .xlsx or .json |
| `approved` | `true` acknowledges permission to process this source |
| `expected_revision` | `0` for a new name or the current revision for a replacement |
| `profile_revision` | Revision returned by [the profile API](KNOWLEDGE.md#phase-04-project-profiles). Omit only if there is no active profile. |

Keep the returned `source_id`, `revision`, `content_sha256`, `parser_version` and `profile_revision`. A new revision returns 201. Identical retries return 200. A new filename with identical active bytes, format and policy returns the existing source. Reuse the original filename for replacements. A stale edit, conflicting operation key or stale profile returns 409. Refresh before submitting a different operation.

### Inspect coverage

GET the same collection for current source metadata. Append `/{source_id}` for active blocks or `/{source_id}/{revision}` for a fixed revision. Use `limit` from 1 to 100 and return `next_cursor` as `cursor` on the same resource. Pin the revision when paging. Each item includes a stable block ID, zero-based ordinal, locator, status, wording and UTF-8 wording digest.

| Adapter | Scope and coordinates |
|---|---|
| TXT and Markdown | Nonblank lines with one-based line numbers and zero-based Unicode character offsets, end exclusive, after removing any UTF-8 BOM. Markdown tracks ATX heading paths. |
| PDF | Embedded text by one-based page and blank-line-separated block. Repeated headings remain at their original locations. Blank or unreadable pages are gaps. No OCR or visual layout reconstruction. |
| DOCX | Main body paragraphs, sections and table rows and cells. Explicit page breaks advance a page segment. Layout pagination, headers, footers and images are outside this scope. Nested tables, field instructions and drawings are unsupported. |
| XLSX | Worksheet names, cell addresses and merged ranges at the anchor cell. Reads stored values, inline text and shared strings. Formula cells, including their cached answers, are skipped. Cell errors are unreadable. Formatting and calculated values are outside scope. |
| JSON | UTF-8 object or array with unique keys. Each scalar has an escaped JSON Pointer and the nearest array index, starting at zero. Number spellings are preserved. |

A `complete` revision has no reported gaps in the supported scope. A `partial` revision lists `unreadable` or `formula_skipped` locations under `gaps`. Check these before downstream review. A source with no readable wording fails with 422. Invalid, encrypted or unsupported packages also return 422. Unsupported extensions return 415 and oversized uploads return 413. A parser crash, timeout or unavailable original store returns 503. Failed replacements leave the previous revision available.

DELETE `/{source_id}` to withdraw all its revisions. A 204 means cleanup finished. A 202 means the rows were withdrawn and file removal is pending. Use the existing `python -m services.ai_agent.reconcile_documents` command for pending cleanup in the configured environment.

### Parser limits

The [local worker](../../../services/ai_agent/rag/requirement_parser.py) receives bytes through standard input with an empty environment. It never extracts ZIP paths to disk or follows remote links. XML parsing rejects DTDs and entities. External Office relationships, macro parts, embedded objects and unsupported archive methods are rejected.

| Resource | Bound |
|---|---|
| File and form | 20 MiB file plus 64 KiB multipart overhead, four form parts |
| ZIP | 512 members, 32 MiB combined expanded size, maximum 200 to 1 per member, stored or deflated |
| Structure | 32 XML levels or JSON path components, 256 characters per JSON key, 2,048 per pointer |
| Pages and sheets | 500 PDF pages or DOCX page segments, 32 worksheets, 10,000 cells |
| Normalized data | 2,000,000 text characters, 10,000 blocks, 16 MiB encoded worker output |
| Worker | 384 MiB address space, 10 CPU seconds, 12 wall-clock seconds |

The [fixtures](../../../tests/test_requirement_sources.py) exercise format equivalence, bounds, failure recovery and authorization. See the extraction instructions below for the next step.

## Phase 06 operating guide

Use the account and project that uploaded the approved source. Grant `requirement_extract`, `requirement_review` and Research → `knowledge` explicitly. Current stakeholder and guidance checks still apply. Removing the extraction grant disables draft access. These endpoints run locally without chat, tools or model usage.

Paths below are relative to `/api/ai-agent/agents/<identifier>/requirements`. Send JSON and a fresh `Idempotency-Key` for each new write. Pass the current profile revision pinned at upload or zero when no profile exists.

1. POST `sources/<source_id>/extract` with `{"source_revision":1,"profile_revision":0,"limit":25}`. Use the latest source. Review each returned block ID, ordinal, locator, outcome and list of requirement IDs.
2. When `next_block` is present, send its value as `after_block` with a new key. Only a processed block in the same revision and extractor version can serve as a cursor. Stop sending batches to pause. A batch commits as a unit. On interruption retry the identical request and key. Reusing a key with different inputs returns 409. A completed retry returns its original receipt and request ID.
3. GET `drafts` for all identities or `review-queue` for flagged and outdated candidates. Use `limit` and `cursor` for pagination. GET `drafts/<requirement_id>` for the latest revision or append `/<revision>` for history. Compare the source sentence and related IDs before interpreting a shared exception. Source or profile changes put older drafts in review and prevent edits. Withdrawing the source deletes dependent drafts and receipts.
4. PUT `drafts/<requirement_id>` with `{"expected_revision":1,"profile_revision":0,"wording":"The client shall retain local drafts."}`. With a profile this requires the decision owner or a review role. Reload on a stale revision or concurrent write conflict. Edits append wording while preserving the original extracted fields, flags and evidence. All revisions remain drafts.

### Coverage and limits

The [english-modal-v1 rules](../../../services/ai_agent/agents/requirement_extraction.py) recognize explicit English shall, must and should obligations within one block. They skip labeled examples and headings, retain shared context and split repeated modals at supported conjunctions. Unclear joins, missing actors or actions and ambiguous exception scope carry review flags. Check the sentence for implied obligations, complex grammar, abbreviations and unsupported units. The action and object are a first-word heuristic. Unknown fields stay null. Classification is deferred to Phase 07.

Each span uses zero-based Unicode code point offsets with an exclusive end in the stored block. Slice the block for each ordered span and join with one space to reproduce the initial wording. The sentence preserves punctuation and omitted conjunctions. SHA-256 digests cover UTF-8 text.

A batch accepts 1–100 blocks and stops before another block after 128 candidates or eight seconds. Blocks over 16,000 characters or 64 candidates yield `too_long` or `too_many_clauses`. Unreadable and skipped formula blocks retain their original outcomes. The cumulative `skipped` count excludes context and examples. A `partial` result with no cursor indicates unresolved gaps. Inspect the pinned source manifest and skipped locations. A `complete` result describes processing coverage only. A failed extraction returns a retryable 503 and leaves earlier committed batches intact.

## Phase 07 operating guide

Grant `requirement_classify` and/or `requirement_normalize` explicitly alongside `requirement_review`, `requirement_extract`, and Research → `knowledge`.

- `POST drafts/<requirement_id>/classify` and `POST drafts/<requirement_id>/normalize` with `{"profile_revision":0}` and an `Idempotency-Key` run deterministic `classify-norm-v1` rules against the current draft revision without mutating `wording`.
- `PUT drafts/<requirement_id>/classification` records a manual override (`levels`, `attributes`, and/or `constraints` with `expected_revision` and `reason`) with `overridden_by`, `overridden_at`, and `override_reason`. Rerunning automated `classify`/`normalize` on that same revision preserves the manual override.
- `GET drafts/<requirement_id>/classification[/<revision>]` returns the stored axes, normalized constraints, flags, `rule_version`, `rationale`, and override provenance.
