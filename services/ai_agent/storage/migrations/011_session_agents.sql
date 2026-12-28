ALTER TABLE ai_sessions
    ADD COLUMN agent_id text NOT NULL DEFAULT 'general',
    ADD COLUMN agent_version text NOT NULL DEFAULT 'general';
