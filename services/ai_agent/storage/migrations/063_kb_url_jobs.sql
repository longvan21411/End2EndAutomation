CREATE TABLE ai_kb_url_jobs (
    job_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id uuid NOT NULL,
    source_id uuid NOT NULL,
    source_revision integer NOT NULL CHECK (source_revision>0),
    preview_id uuid NOT NULL UNIQUE,
    request_key text NOT NULL,
    state text NOT NULL DEFAULT 'queued'
        CHECK (state IN ('queued','running','failed','cancelled','succeeded')),
    stage text NOT NULL DEFAULT 'queued',
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 3),
    lease uuid,
    lease_until timestamptz,
    due_at timestamptz NOT NULL DEFAULT now(),
    error_code text,
    document_id uuid,
    revision integer,
    chunk_count integer,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (owner_id, request_key),
    FOREIGN KEY (owner_id,source_id) REFERENCES ai_kb_url_sources(owner_id,id),
    CHECK ((state='running')=(lease IS NOT NULL AND lease_until IS NOT NULL)),
    CHECK ((state='succeeded')=(document_id IS NOT NULL))
);
-- Each account has only one pending preview. Bound outstanding work to that slot.
CREATE UNIQUE INDEX ai_kb_url_active_job ON ai_kb_url_jobs(owner_id)
    WHERE state IN ('queued','running');
CREATE INDEX ai_kb_url_job_due ON ai_kb_url_jobs(due_at) WHERE state='queued';
CREATE INDEX ai_kb_url_job_reclaim ON ai_kb_url_jobs(lease_until) WHERE state='running';
CREATE INDEX ai_kb_url_job_history ON ai_kb_url_jobs(owner_id,source_id,created_at DESC,job_id);

CREATE TABLE ai_kb_url_job_events (
    sequence bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id uuid NOT NULL REFERENCES ai_kb_url_jobs ON DELETE CASCADE,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    state text NOT NULL,
    stage text NOT NULL,
    attempt integer NOT NULL,
    error_code text
);
CREATE INDEX ai_kb_url_job_steps ON ai_kb_url_job_events(job_id,sequence);

CREATE FUNCTION ai_record_kb_job() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO ai_kb_url_job_events(job_id,state,stage,attempt,error_code)
        VALUES (NEW.job_id,NEW.state,NEW.stage,NEW.attempts,NEW.error_code);
    RETURN NEW;
END
$$;
CREATE TRIGGER ai_kb_url_job_changes AFTER INSERT OR UPDATE OF state,stage
    ON ai_kb_url_jobs FOR EACH ROW EXECUTE FUNCTION ai_record_kb_job();
