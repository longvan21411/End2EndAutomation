CREATE TABLE ai_research_sync (
    document_id uuid PRIMARY KEY REFERENCES ai_documents ON DELETE CASCADE,
    provider text NOT NULL CHECK(provider IN ('url','confluence','sharepoint')),
    auto_update boolean NOT NULL DEFAULT false,
    next_check timestamptz NOT NULL DEFAULT now(),
    checked_at timestamptz,
    outcome text NOT NULL DEFAULT 'pending'
);
CREATE INDEX ai_research_sync_due ON ai_research_sync(next_check,document_id);

INSERT INTO ai_research_sync(document_id,provider)
SELECT document_id, CASE
    WHEN source LIKE 'https://%.atlassian.net/wiki/pages/viewpage.action?pageId=%' THEN 'confluence'
    WHEN source LIKE 'https://%.sharepoint.com/%' THEN 'sharepoint'
    ELSE 'url' END
FROM ai_documents WHERE scope='knowledge' AND source LIKE 'https://%' AND revision>0
AND status!='deleting';
