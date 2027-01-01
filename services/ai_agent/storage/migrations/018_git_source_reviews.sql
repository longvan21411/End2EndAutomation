-- Review metadata never grants access. Keep earlier decisions across reindexing.
CREATE TABLE ai_git_source_reviews (
    agent_id text NOT NULL,
    document_id uuid NOT NULL REFERENCES ai_documents ON DELETE CASCADE,
    revision integer NOT NULL CHECK (revision > 0),
    topic text NOT NULL CHECK (length(topic) BETWEEN 1 AND 100),
    steward text NOT NULL CHECK (length(steward) BETWEEN 1 AND 120),
    reviewed_by uuid NOT NULL REFERENCES ai_principals,
    reviewed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (agent_id, document_id, revision)
);
CREATE INDEX ai_git_source_document ON ai_git_source_reviews(document_id);
