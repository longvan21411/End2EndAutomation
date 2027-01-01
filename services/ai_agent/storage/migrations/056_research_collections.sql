CREATE TABLE ai_research_collections (
    collection_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id uuid NOT NULL REFERENCES ai_principals,
    name text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 120),
    description text NOT NULL DEFAULT '',
    revision integer NOT NULL DEFAULT 1 CHECK (revision > 0),
    archived boolean NOT NULL DEFAULT false,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX ai_research_active_name
    ON ai_research_collections(owner_id, lower(name)) WHERE NOT archived;
CREATE INDEX ai_research_owner ON ai_research_collections(owner_id, collection_id);
