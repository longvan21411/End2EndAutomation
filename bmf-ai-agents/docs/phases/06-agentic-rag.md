# AI Phase 06 — Agentic RAG and semantic memory

Start with notebook 05 and the Phase 05 retriever.

## Implementation

Route greetings, factual questions and follow-ups. Select sources, rewrite ambiguous queries, accumulate evidence, refine searches and validate citations. Default to three searches. Record queries and source references. Keep full history in PostgreSQL. Index eligible user memories in bmf_chat_memory and approved lessons in bmf_lessons_learned. Keep prior answers distinct from verified sources and propagate deletion.

## Verification

Replay no-search, single-search, multi-search, budget exhaustion and missing evidence cases offline. Check follow-ups, cross-session recall, deletion and user isolation.
