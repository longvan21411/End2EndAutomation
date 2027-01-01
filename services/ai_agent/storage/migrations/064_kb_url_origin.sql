CREATE OR REPLACE FUNCTION ai_kb_visible(did uuid) RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT d.kb_source_id IS NULL OR (
        d.status='ready' AND EXISTS (
            SELECT FROM ai_kb_url_pages p
            JOIN ai_kb_url_sources s ON s.id=p.source_id
            WHERE p.document_id=d.document_id AND p.source_id=d.kb_source_id
            AND p.document_revision=d.revision AND p.access_state='ready'
            AND p.citation_url=d.source
            AND s.archived_at IS NULL AND s.url=d.source AND p.url=s.url
            AND EXISTS (SELECT FROM unnest(string_to_array(
                current_setting('ai.url_roots',true),',')) AS root
                WHERE root<>'' AND starts_with(s.url,root))
        )
    ) FROM ai_documents d WHERE d.document_id=did
$$;
