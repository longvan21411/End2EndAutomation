CREATE TABLE ai_research_assignments (
    collection_id uuid NOT NULL REFERENCES ai_research_collections ON DELETE CASCADE,
    agent_id text NOT NULL CHECK(agent_id <> 'general'),
    configuration text NOT NULL,
    PRIMARY KEY (collection_id, agent_id)
);
CREATE INDEX ai_research_target ON ai_research_assignments(agent_id, collection_id);
ALTER TABLE ai_sessions ADD COLUMN research_corpus text;
