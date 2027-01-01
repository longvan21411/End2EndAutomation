-- A null policy preserves all historical React/Node publications and citations.
ALTER TABLE ai_official_sources ADD COLUMN design jsonb
    CHECK (design IS NULL OR jsonb_typeof(design) = 'object');
