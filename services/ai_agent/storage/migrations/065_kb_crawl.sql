ALTER TABLE ai_research_url_previews ADD COLUMN crawl jsonb;
ALTER TABLE ai_kb_url_jobs ADD COLUMN crawl jsonb,
    ADD COLUMN reads integer NOT NULL DEFAULT 0,
    ADD COLUMN charged_bytes bigint NOT NULL DEFAULT 0,
    ADD COLUMN last_read timestamptz,
    ADD COLUMN exclusions jsonb NOT NULL DEFAULT '{}';
ALTER TABLE ai_kb_url_pages ADD COLUMN page_id uuid UNIQUE NOT NULL DEFAULT gen_random_uuid(),
    ADD COLUMN crawl_directory text;
CREATE TABLE ai_kb_crawl (
    position bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id uuid NOT NULL REFERENCES ai_kb_url_jobs ON DELETE CASCADE,
    url text NOT NULL, parent text, depth integer NOT NULL CHECK(depth BETWEEN 0 AND 2),
    outcome text NOT NULL DEFAULT 'pending', UNIQUE(job_id,url)
);
CREATE OR REPLACE FUNCTION ai_kb_visible(did uuid) RETURNS boolean
LANGUAGE sql STABLE AS $$
    SELECT d.kb_source_id IS NULL OR (
        d.status='ready' AND EXISTS (
            SELECT FROM ai_kb_url_pages p
            JOIN ai_kb_url_sources s ON s.id=p.source_id
            WHERE p.document_id=d.document_id AND p.source_id=d.kb_source_id
            AND p.document_revision=d.revision AND p.access_state='ready'
            AND p.citation_url=d.source
            AND s.archived_at IS NULL AND p.url=d.source
            AND (s.url=p.url OR (p.crawl_directory IS NOT NULL
                AND p.crawl_directory=regexp_replace(s.url,'[^/]*$','')
                AND starts_with(p.url,p.crawl_directory)))
            AND EXISTS (SELECT FROM unnest(string_to_array(
                current_setting('ai.url_roots',true),',')) AS root
                WHERE root<>'' AND starts_with(s.url,root) AND starts_with(p.url,root))
        )
    ) FROM ai_documents d WHERE d.document_id=did
$$;
