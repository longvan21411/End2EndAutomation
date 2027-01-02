ALTER TABLE ai_kb_url_jobs ADD COLUMN schedule_generation integer,
    ADD COLUMN occurrence timestamptz,
    ADD COLUMN baseline_id uuid,
    ADD FOREIGN KEY(owner_id,source_id,baseline_id)
        REFERENCES ai_kb_url_jobs(owner_id,source_id,job_id);
CREATE UNIQUE INDEX ai_kb_occurrence ON ai_kb_url_jobs(source_id,schedule_generation,occurrence)
    WHERE occurrence IS NOT NULL;
ALTER TABLE ai_kb_inventory ADD COLUMN digest text, ADD COLUMN observation text;
CREATE TABLE ai_kb_website_sync (
    source_id uuid PRIMARY KEY, owner_id uuid NOT NULL, generation integer NOT NULL,
    template uuid NOT NULL, interval_minutes integer NOT NULL CHECK(interval_minutes>0),
    add_pages boolean NOT NULL, replace_pages boolean NOT NULL, next_due timestamptz,
    last_attempt timestamptz, last_complete uuid NOT NULL,
    FOREIGN KEY(owner_id,source_id,template)
        REFERENCES ai_kb_url_jobs(owner_id,source_id,job_id),
    FOREIGN KEY(owner_id,source_id,last_complete)
        REFERENCES ai_kb_url_jobs(owner_id,source_id,job_id)
);
CREATE INDEX ai_kb_website_due ON ai_kb_website_sync(next_due) WHERE next_due IS NOT NULL;
CREATE FUNCTION ai_kb_stop_site_sync() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    UPDATE ai_kb_website_sync SET next_due=NULL,generation=generation+1 WHERE source_id=NEW.id;
    RETURN NEW;
END $$;
CREATE TRIGGER ai_kb_stop_site_sync AFTER UPDATE OF revision ON ai_kb_url_sources
    FOR EACH ROW EXECUTE FUNCTION ai_kb_stop_site_sync();
