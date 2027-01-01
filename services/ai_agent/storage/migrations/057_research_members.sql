ALTER TABLE ai_research_collections ADD COLUMN category text NOT NULL DEFAULT 'overview';
CREATE TABLE ai_research_members (
    collection_id uuid NOT NULL REFERENCES ai_research_collections ON DELETE CASCADE,
    document_id uuid NOT NULL REFERENCES ai_documents ON DELETE CASCADE,
    document_revision integer NOT NULL CHECK(document_revision > 0),
    PRIMARY KEY (collection_id, document_id)
);
CREATE INDEX ai_research_by_document ON ai_research_members(document_id);
