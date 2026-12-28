ALTER TABLE ai_documents ADD COLUMN embedding_tokens bigint CHECK (embedding_tokens >= 0);
