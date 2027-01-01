CREATE TABLE ai_documents (
    document_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id uuid REFERENCES ai_principals,
    scope text NOT NULL CHECK (scope IN ('knowledge','repository')),
    CHECK ((scope='repository') = (owner_id IS NULL)),
    source text NOT NULL,
    content_hash text NOT NULL,
    revision integer NOT NULL DEFAULT 0,
    last_revision integer NOT NULL DEFAULT 0,
    chunk_count integer NOT NULL DEFAULT 0,
    status text NOT NULL CHECK (status IN ('indexing','ready','failed','deleting')),
    error text,
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE NULLS NOT DISTINCT (owner_id, source)
);
CREATE UNIQUE INDEX ai_document_hash ON ai_documents (owner_id,content_hash)
    WHERE owner_id IS NOT NULL AND revision>0 AND status != 'deleting';
CREATE TABLE ai_chunks (
    document_id uuid REFERENCES ai_documents ON DELETE CASCADE,
    revision integer NOT NULL,
    ordinal integer NOT NULL,
    vector_id text UNIQUE NOT NULL,
    excerpt text NOT NULL,
    locator jsonb NOT NULL,
    version text NOT NULL,
    PRIMARY KEY(document_id,revision,ordinal)
);
-- A staged revision is also a durable cleanup job until activation.
CREATE TABLE ai_revision_cleanup (
    document_id uuid REFERENCES ai_documents ON DELETE CASCADE,
    revision integer NOT NULL,
    PRIMARY KEY (document_id,revision)
);
ALTER TABLE ai_messages ADD COLUMN retrieval_options jsonb NOT NULL DEFAULT '{}';
