# Phase 08 · Content Extraction and Cleaning

[Plan](../IMPLEMENTATION_PLAN.md) · [Register](../IMPLEMENTATION_STATUS.md) · [Execution rules](../MASTER_PROMPT.md)

## Objective

Preserve useful page structure while excluding unrelated and executable content.

## Scope

Supported formats within current reader limits. Preserve behavior outside this phase.

## Prerequisites

Verify [Phase 07](07-url-content-acquisition.md) and earlier evidence. Agree a representative set of supported formats and expected excerpts.

## Existing functionality to reuse

Existing split, format detection and bounded parsers. Check the [inventory](../AUDIT.md) against the current revision.

## Relevant files and modules

[rag/ingest.py](../../../../services/ai_agent/rag/ingest.py), [rag/url_fetch.py](../../../../services/ai_agent/rag/url_fetch.py), [storage/research_urls.py](../../../../services/ai_agent/storage/research_urls.py)

Also inspect [rag/requirement_parser.py](../../../../services/ai_agent/rag/requirement_parser.py).

## Detailed implementation steps

1. Capture golden HTML and document fixtures.
2. Preserve heading context, list order, table headers and code whitespace while excluding chrome.
3. Use the same normalized extraction for preview and indexing.
4. Extend PageText in the existing isolated parser. It currently flattens whitespace. Preserve parser limits and PageLinks behavior. Version the output and define explicit reindexing for changed extraction with unchanged source bytes.

## Backend requirements

Bound parser work and classify empty or unsupported results.

## Frontend requirements

Render inert excerpts and useful unsupported-format feedback.

## Database requirements

Track parser version and source location using existing metadata where possible.

## Security requirements

Forbid scripts, remote resource loads and parser side effects. Apply the [security controls](../SECURITY.md).

## Automated tests

Compare golden snippets, malformed pages, empty content and over-limit inputs. Verify preview and chunk parity.

## Manual verification

Inspect a synthetic manual containing navigation, code, a table and instruction-like text.

## Acceptance criteria

Expected passages survive, excluded material is absent and no resource is executed or fetched.

Verify code indentation, table alignment, locator stability and no regressions for JSON, Markdown, PDF, DOCX or XLSX.

## Regression checks

Run shared RAG parser and existing document format checks. Use the [evaluation matrix](../EVALUATION.md).

## Definition of done

Fixture checks, manual verification and regressions pass. Record the acceptance result and evidence before advancing. Stop on any missing required check.

## Required verification evidence

Golden fixture diff and extraction counts. Include revision, commands, environment, evidence level, outcomes, skips and cleanup in the register.

## Dependencies on subsequent phases

[Phase 09 · Knowledge Processing and Storage](09-knowledge-processing-and-storage.md) depends on this result. Hand off golden fixture diff and extraction counts.
