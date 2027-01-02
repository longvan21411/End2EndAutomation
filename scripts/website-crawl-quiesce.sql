-- Run only after admission, scheduler and worker shutdown.
BEGIN;
SET LOCAL lock_timeout = '5s';
LOCK TABLE ai_kb_url_jobs, ai_research_url_previews IN SHARE ROW EXCLUSIVE MODE;
DO $$
BEGIN
    IF EXISTS (SELECT FROM ai_kb_url_jobs WHERE state IN ('queued','running')) THEN
        RAISE EXCEPTION 'Drain Website Crawl jobs before rollback';
    END IF;
END $$;
DELETE FROM ai_research_url_previews WHERE purpose='kb_url';
UPDATE ai_kb_selection SET expires_at=now() WHERE expires_at>now();
COMMIT;
