CREATE TABLE ai_principals (
    owner_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    issuer text NOT NULL DEFAULT 'configured-token',
    subject text NOT NULL,
    memory_enabled boolean NOT NULL DEFAULT false,
    UNIQUE (issuer, subject)
);

CREATE TABLE ai_sessions (
    session_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id uuid NOT NULL REFERENCES ai_principals,
    title text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (session_id, owner_id)
);
CREATE INDEX ai_recent ON ai_sessions (owner_id, updated_at DESC, session_id DESC);

CREATE TABLE ai_messages (
    message_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id uuid NOT NULL,
    owner_id uuid NOT NULL,
    sequence bigint NOT NULL,
    role text NOT NULL CHECK (role IN ('user', 'assistant')),
    content text NOT NULL,
    model text,
    usage jsonb,
    citations jsonb NOT NULL DEFAULT '[]',
    tools_used jsonb NOT NULL DEFAULT '[]',
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    -- Chat replay is scoped to the owner. The adjacent assistant row is the result.
    request_key text,
    expires_at timestamptz,
    FOREIGN KEY (session_id, owner_id) REFERENCES ai_sessions (session_id, owner_id) ON DELETE CASCADE,
    UNIQUE (session_id, sequence),
    UNIQUE (owner_id, request_key)
);
