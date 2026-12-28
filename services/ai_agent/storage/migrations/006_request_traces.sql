-- Only access metadata. Prompt text and outcomes stay in their original tables.
CREATE TABLE ai_request_traces (
    request_id text PRIMARY KEY,
    owner_id uuid NOT NULL REFERENCES ai_principals,
    session_id uuid,
    workflow_id uuid,
    method text NOT NULL,
    path text NOT NULL,
    status_code integer,
    duration_ms double precision,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    FOREIGN KEY (session_id,owner_id) REFERENCES ai_sessions(session_id,owner_id) ON DELETE CASCADE,
    FOREIGN KEY (workflow_id,owner_id) REFERENCES ai_workflows(workflow_id,owner_id) ON DELETE CASCADE
);
CREATE INDEX ai_trace_recent ON ai_request_traces(owner_id, created_at DESC, request_id);
