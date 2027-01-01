ALTER TABLE ai_research_url_previews
    ADD COLUMN purpose text NOT NULL DEFAULT 'research',
    ADD COLUMN source_id uuid,
    ADD COLUMN source_revision integer,
    ADD FOREIGN KEY (owner_id, source_id) REFERENCES ai_kb_url_sources(owner_id,id),
    ADD CHECK ((purpose='research' AND source_id IS NULL AND source_revision IS NULL)
        OR (purpose='kb_url' AND source_id IS NOT NULL AND source_revision IS NOT NULL
            AND source_revision>0));

ALTER TABLE ai_documents ADD COLUMN kb_source_id uuid,
    ADD FOREIGN KEY (owner_id,kb_source_id) REFERENCES ai_kb_url_sources(owner_id,id),
    ADD CHECK (kb_source_id IS NULL OR owner_id IS NOT NULL);

-- No configured roots means no access to managed results. Unmanaged rows keep existing rules.
CREATE FUNCTION ai_kb_visible(did uuid) RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT d.kb_source_id IS NULL OR (
        d.status='ready' AND EXISTS (
            SELECT FROM ai_kb_url_pages p
            JOIN ai_kb_url_sources s ON s.id=p.source_id
            WHERE p.document_id=d.document_id AND p.source_id=d.kb_source_id
            AND p.document_revision=d.revision AND p.access_state='ready'
            AND s.archived_at IS NULL AND s.url=d.source AND p.url=s.url
            AND EXISTS (SELECT FROM unnest(string_to_array(
                current_setting('ai.url_roots',true),',')) AS root
                WHERE root<>'' AND starts_with(s.url,root))
        )
    ) FROM ai_documents d WHERE d.document_id=did
$$;
