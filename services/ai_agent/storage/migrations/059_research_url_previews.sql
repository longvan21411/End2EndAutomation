CREATE TABLE ai_research_url_previews (
    owner_id uuid PRIMARY KEY REFERENCES ai_principals ON DELETE CASCADE,
    preview_id uuid NOT NULL DEFAULT gen_random_uuid(),
    source text NOT NULL,
    checksum text NOT NULL,
    document_id uuid,
    revision integer NOT NULL,
    expires_at timestamptz NOT NULL
);
