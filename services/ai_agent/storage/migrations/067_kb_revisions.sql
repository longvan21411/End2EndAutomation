CREATE TABLE ai_kb_revisions (
    event_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    page_id uuid NOT NULL REFERENCES ai_kb_url_pages(page_id),
    document_id uuid,
    revision integer,
    digest text,
    parser_version text,
    retrieved_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    retired_at timestamptz,
    outcome text NOT NULL CHECK (outcome IN ('published','duplicate','withdrawn')),
    CHECK (outcome <> 'published' OR
        (document_id IS NOT NULL AND revision IS NOT NULL AND digest IS NOT NULL))
);
CREATE INDEX ai_kb_revision_history ON ai_kb_revisions(page_id, sequence DESC);
CREATE UNIQUE INDEX ai_kb_live_revision ON ai_kb_revisions(page_id)
    WHERE outcome='published' AND retired_at IS NULL;

INSERT INTO ai_kb_revisions(page_id,document_id,revision,digest,parser_version,retrieved_at,
    retired_at,outcome)
SELECT p.page_id,d.document_id,d.revision,d.content_hash,c.locator->>'parser',
    coalesce(p.checked_at,d.updated_at),
    CASE WHEN p.access_state='withdrawn' THEN coalesce(s.archived_at,now()) END,'published'
FROM ai_kb_url_pages p JOIN ai_documents d ON d.document_id=p.document_id
JOIN ai_kb_url_sources s ON s.id=p.source_id
LEFT JOIN ai_chunks c ON c.document_id=d.document_id AND c.revision=d.revision AND c.ordinal=0
WHERE d.kb_source_id=p.source_id AND d.revision=p.document_revision AND d.source=p.url;

CREATE FUNCTION ai_kb_record_page() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.access_state='withdrawn' OR
       (TG_OP='UPDATE' AND OLD.document_id IS NOT NULL AND NEW.document_id IS NULL) THEN
        IF TG_OP='UPDATE' AND OLD.access_state='withdrawn' THEN RETURN NEW; END IF;
        UPDATE ai_kb_revisions SET retired_at=clock_timestamp()
            WHERE page_id=NEW.page_id AND outcome='published' AND retired_at IS NULL;
        INSERT INTO ai_kb_revisions(page_id,document_id,revision,outcome)
            VALUES (NEW.page_id,OLD.document_id,OLD.document_revision,'withdrawn');
    ELSIF NEW.access_state='ready' AND NEW.document_id IS NOT NULL THEN
        IF EXISTS (SELECT FROM ai_kb_revisions WHERE page_id=NEW.page_id
            AND outcome='published' AND retired_at IS NULL
            AND document_id=NEW.document_id AND revision=NEW.document_revision)
            THEN RETURN NEW; END IF;
        UPDATE ai_kb_revisions SET retired_at=clock_timestamp()
            WHERE page_id=NEW.page_id AND outcome='published' AND retired_at IS NULL;
        INSERT INTO ai_kb_revisions(page_id,document_id,revision,digest,parser_version,outcome)
        SELECT NEW.page_id,d.document_id,d.revision,d.content_hash,c.locator->>'parser','published'
        FROM ai_documents d LEFT JOIN ai_chunks c
            ON c.document_id=d.document_id AND c.revision=d.revision AND c.ordinal=0
        WHERE d.document_id=NEW.document_id AND d.owner_id=NEW.owner_id
            AND d.kb_source_id=NEW.source_id AND d.revision=NEW.document_revision
            AND d.source=NEW.url AND d.status='ready';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER ai_kb_revision_change AFTER INSERT OR UPDATE ON ai_kb_url_pages
    FOR EACH ROW EXECUTE FUNCTION ai_kb_record_page();
