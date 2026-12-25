# AI Phase 05 — Persistent RAG and document management

See the [setup and recovery guide](../RAG.md) and [isolated verification script](../../../scripts/check-ai-rag.sh). Start with notebook 04, the sample PDF and ChromaDB service.

## Implementation

Store original files persistently and track ownership, hashes and indexing status in PostgreSQL. Load PDF, text, Markdown and approved repository docs. Split with configurable overlap and preserve source and page metadata. Use local MiniLM and Chroma HTTP with stable bmf_knowledge and bmf_repository collections.

Support upload, list, detail, delete and reindex under /api/ai-agent/documents, POST /api/ai-agent/search and a repository indexing command. Filter access before retrieval. Add top-k cited chat answers and handle missing evidence. Replace stale chunks on updates.

## Verification

Index the sample and check GET /metrics on page 1. Restart the app and ChromaDB and retrieve without reindexing. Test duplicates, edits, deletion, missing answers and cross-user isolation.
