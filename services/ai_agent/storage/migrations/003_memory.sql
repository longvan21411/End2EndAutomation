ALTER TABLE ai_messages ADD COLUMN retrieval jsonb NOT NULL DEFAULT '{}',
    ADD UNIQUE (owner_id, message_id);

-- A null source is a durable deletion job. Never copy chat content here.
CREATE TABLE ai_memory_entries (
    vector_id text PRIMARY KEY,
    owner_id uuid NOT NULL REFERENCES ai_principals,
    message_id uuid,
    kind text NOT NULL CHECK (kind IN ('chat_memory','lessons_learned')),
    approved_at timestamptz NOT NULL DEFAULT now(),
    embedding_version text NOT NULL DEFAULT 'all-MiniLM-L6-v2:excerpt-v1',
    ready boolean NOT NULL DEFAULT false,
    FOREIGN KEY (owner_id,message_id) REFERENCES ai_messages(owner_id,message_id)
        ON DELETE SET NULL (message_id)
);
CREATE INDEX ai_memory_owner ON ai_memory_entries(owner_id,kind,message_id);
