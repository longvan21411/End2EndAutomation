CREATE TABLE ai_user_agents (
    agent_id text PRIMARY KEY CHECK (agent_id <> 'general'),
    version text NOT NULL,
    enabled boolean NOT NULL,
    revision bigint NOT NULL DEFAULT 1,
    updated_by uuid NOT NULL REFERENCES ai_principals,
    updated_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (agent_id, version) REFERENCES ai_agent_versions(agent_id, version)
);
