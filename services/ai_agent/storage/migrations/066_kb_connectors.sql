ALTER TABLE ai_kb_url_sources
    DROP CONSTRAINT ai_kb_url_sources_provider_check,
    ADD COLUMN resource_id text,
    ADD CHECK (provider IN ('url','confluence','sharepoint')),
    ADD CHECK ((provider='url')=(resource_id IS NULL));
ALTER TABLE ai_research_url_previews ADD COLUMN grant_id text;
ALTER TABLE ai_kb_url_pages ADD COLUMN grant_id text;

ALTER FUNCTION ai_kb_visible(uuid) RENAME TO ai_kb_public_visible;
CREATE FUNCTION ai_kb_visible(did uuid) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT CASE WHEN s.provider IS NULL OR s.provider='url' THEN ai_kb_public_visible(did)
        ELSE d.status='ready' AND s.archived_at IS NULL AND s.url=d.source AND EXISTS (
            SELECT FROM ai_kb_url_pages p
            WHERE p.document_id=did AND p.source_id=s.id AND p.owner_id=d.owner_id
            AND p.document_revision=d.revision AND p.access_state='ready'
            AND p.url=s.url AND p.citation_url=s.url
            AND p.checked_at > statement_timestamp()-interval '15 minutes'
            AND p.grant_id=current_setting('ai.' || s.provider || '_grant', true)
        ) END
    FROM ai_documents d LEFT JOIN ai_kb_url_sources s ON s.id=d.kb_source_id
    WHERE d.document_id=did
$$;
