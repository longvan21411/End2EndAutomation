-- Keep only workflow POST access records beyond the rolling request feed.
CREATE TABLE ai_prompt_logs (
    request_id text PRIMARY KEY,
    workflow_id uuid NOT NULL,
    owner_id uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    level text NOT NULL,
    message text NOT NULL,
    status_code integer NOT NULL,
    duration_ms double precision NOT NULL,
    error_code text,
    FOREIGN KEY (workflow_id,owner_id)
        REFERENCES ai_workflows(workflow_id,owner_id) ON DELETE CASCADE
);
CREATE INDEX ai_prompt_log_order ON ai_prompt_logs(workflow_id,created_at);
