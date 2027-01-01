ALTER TABLE ai_kb_url_sources
    ADD COLUMN sync_interval integer CHECK (sync_interval BETWEEN 1 AND 525600),
    ADD COLUMN auto_update boolean NOT NULL DEFAULT false,
    ADD CHECK (NOT auto_update OR sync_interval IS NOT NULL);

ALTER TABLE ai_research_sync
    ADD COLUMN managed_source uuid REFERENCES ai_kb_url_sources(id),
    ADD COLUMN replacement_due timestamptz,
    ADD COLUMN last_success timestamptz,
    ADD COLUMN retries integer NOT NULL DEFAULT 0;
CREATE INDEX ai_sync_source ON ai_research_sync(managed_source)
    WHERE managed_source IS NOT NULL;

-- A later confirmed import may add pages to an already scheduled source.
CREATE FUNCTION ai_kb_enroll_page() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO ai_research_sync(document_id,provider,managed_source,auto_update,replacement_due)
    SELECT NEW.document_id,provider,id,auto_update,now() FROM ai_kb_url_sources
    WHERE id=NEW.source_id AND sync_interval IS NOT NULL AND archived_at IS NULL
    ON CONFLICT(document_id) DO NOTHING;
    RETURN NEW;
END $$;
CREATE TRIGGER ai_kb_enroll AFTER INSERT OR UPDATE OF document_id ON ai_kb_url_pages
    FOR EACH ROW WHEN (NEW.document_id IS NOT NULL AND NEW.access_state='ready')
    EXECUTE FUNCTION ai_kb_enroll_page();
