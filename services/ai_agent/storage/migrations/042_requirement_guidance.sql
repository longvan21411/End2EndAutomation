-- Existing publications stay outside Requirement retrieval.
ALTER TABLE ai_official_sources ADD COLUMN requirement jsonb
    CHECK (requirement IS NULL OR (
        jsonb_typeof(requirement) = 'object' AND design IS NULL AND publisher = 'requirement'
    ));
