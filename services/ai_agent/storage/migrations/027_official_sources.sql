-- The document revision pointer activates metadata and chunks together.
CREATE TABLE ai_official_sources (
    document_id uuid NOT NULL REFERENCES ai_documents ON DELETE CASCADE,
    revision integer NOT NULL CHECK (revision > 0),
    publisher text NOT NULL,
    version text NOT NULL,
    url text NOT NULL,
    section text NOT NULL,
    rights text NOT NULL,
    file_sha256 text NOT NULL,
    section_sha256 text NOT NULL,
    approved_by uuid NOT NULL REFERENCES ai_principals,
    retrieved_at timestamptz NOT NULL DEFAULT now(),
    retired_at timestamptz,
    PRIMARY KEY (document_id, revision)
);
