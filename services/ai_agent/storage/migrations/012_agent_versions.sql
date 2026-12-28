-- Append-only application snapshots. Existing sessions retain their original binding.
CREATE TABLE ai_agent_versions (
    agent_id text NOT NULL,
    version text NOT NULL,
    configuration jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (agent_id, version)
);
ALTER TABLE ai_sessions ADD COLUMN configuration_version text,
    ADD FOREIGN KEY (agent_id, configuration_version)
    REFERENCES ai_agent_versions(agent_id, version);
