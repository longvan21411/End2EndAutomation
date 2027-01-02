ALTER TABLE ai_kb_url_jobs ADD COLUMN website jsonb,
    ADD COLUMN inventory_id uuid,
    ADD COLUMN snapshot bigint NOT NULL DEFAULT 0,
    ADD UNIQUE(owner_id,source_id,job_id),
    ADD FOREIGN KEY(owner_id,source_id,inventory_id)
        REFERENCES ai_kb_url_jobs(owner_id,source_id,job_id),
    DROP CONSTRAINT ai_kb_url_jobs_check1,
    ADD CHECK (website IS NOT NULL OR (state='succeeded')=(document_id IS NOT NULL));

CREATE TABLE ai_kb_inventory (
    position bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id uuid NOT NULL REFERENCES ai_kb_url_jobs ON DELETE CASCADE,
    url text NOT NULL, via text NOT NULL, parent text, depth integer NOT NULL,
    outcome text NOT NULL, attempts integer NOT NULL DEFAULT 0,
    UNIQUE(job_id,url)
);
CREATE INDEX ai_kb_inventory_due ON ai_kb_inventory(job_id,depth,position)
    WHERE outcome='pending';
CREATE TABLE ai_kb_selection (
    token uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id uuid NOT NULL, source_id uuid NOT NULL, inventory_id uuid NOT NULL,
    positions bigint[] NOT NULL, expires_at timestamptz NOT NULL DEFAULT now()+interval '15 minutes',
    FOREIGN KEY(owner_id,source_id,inventory_id)
        REFERENCES ai_kb_url_jobs(owner_id,source_id,job_id) ON DELETE CASCADE
);
CREATE TABLE ai_kb_host_clock(host text PRIMARY KEY, next_read timestamptz NOT NULL);
ALTER TABLE ai_kb_url_pages ADD COLUMN website_job uuid REFERENCES ai_kb_url_jobs;
CREATE OR REPLACE FUNCTION ai_kb_public_visible(did uuid) RETURNS boolean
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
                AND (p.crawl_directory=regexp_replace(s.url,'[^/]*$','') OR EXISTS (
                    SELECT FROM ai_kb_url_jobs j WHERE j.job_id=p.website_job
                    AND j.source_id=s.id AND j.website->>'directory'=p.crawl_directory
                    AND EXISTS (SELECT FROM ai_kb_inventory i WHERE i.job_id=j.job_id
                        AND i.url=p.url AND i.outcome IN ('imported','unchanged'))))
                AND starts_with(p.url,p.crawl_directory)))
            AND EXISTS (SELECT FROM unnest(string_to_array(
                current_setting('ai.url_roots',true),',')) AS root
                WHERE root<>'' AND starts_with(s.url,root) AND starts_with(p.url,root))
        )
    ) FROM ai_documents d WHERE d.document_id=did
$$;
CREATE FUNCTION ai_kb_snapshot() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.snapshot := OLD.snapshot+1;
    IF NEW.state IN ('cancelled','failed') THEN
        UPDATE ai_kb_inventory SET outcome=NEW.state WHERE job_id=NEW.job_id AND outcome='pending';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER ai_kb_snapshot_update BEFORE UPDATE ON ai_kb_url_jobs
    FOR EACH ROW WHEN (OLD.website IS NOT NULL) EXECUTE FUNCTION ai_kb_snapshot();
