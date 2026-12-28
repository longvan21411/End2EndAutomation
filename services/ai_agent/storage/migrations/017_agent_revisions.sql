-- Only managed saves and their original built-in defaults are restore targets.
CREATE TABLE ai_agent_revisions (
    entry_id uuid NOT NULL UNIQUE DEFAULT gen_random_uuid(),
    agent_id text NOT NULL,
    revision bigint NOT NULL CHECK (revision >= 0),
    version text NOT NULL,
    enabled boolean NOT NULL,
    operation text NOT NULL CHECK (operation IN ('default','baseline','create','edit','restore')),
    changed_by uuid REFERENCES ai_principals,
    changed_at timestamptz,
    restored_from bigint,
    PRIMARY KEY (agent_id, revision),
    FOREIGN KEY (agent_id, version) REFERENCES ai_agent_versions(agent_id, version),
    FOREIGN KEY (agent_id, restored_from) REFERENCES ai_agent_revisions(agent_id, revision),
    CHECK ((operation = 'restore') = (restored_from IS NOT NULL)),
    CHECK (restored_from < revision),
    CHECK (operation = 'default' OR (changed_by IS NOT NULL AND changed_at IS NOT NULL))
);

-- Snapshot creation time can predate publication. Only the current pointer has provenance.
INSERT INTO ai_agent_revisions
    (agent_id,revision,version,enabled,operation,changed_by,changed_at)
SELECT agent_id,revision,version,enabled,'baseline',updated_by,updated_at
FROM ai_user_agents;
