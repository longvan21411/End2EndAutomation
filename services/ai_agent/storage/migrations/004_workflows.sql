-- The workflow UUID is also the LangGraph thread ID.
CREATE TABLE ai_workflows (
    workflow_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id uuid NOT NULL,
    session_id uuid NOT NULL,
    sequence bigint NOT NULL,
    status text NOT NULL DEFAULT 'running' CHECK (status IN
        ('running','awaiting_approval','completed','rejected','failed')),
    step text NOT NULL DEFAULT 'plan',
    attempts integer NOT NULL DEFAULT 0,
    draft jsonb,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE(session_id,sequence),
    UNIQUE(workflow_id,owner_id),
    FOREIGN KEY(session_id,owner_id) REFERENCES ai_sessions(session_id,owner_id) ON DELETE CASCADE,
    FOREIGN KEY(session_id,sequence) REFERENCES ai_messages(session_id,sequence) ON DELETE CASCADE
);
CREATE UNIQUE INDEX ai_workflow_active ON ai_workflows(session_id)
    WHERE status IN ('running','awaiting_approval');
CREATE INDEX ai_workflow_listing ON ai_workflows(owner_id,created_at DESC,workflow_id DESC);

CREATE TABLE ai_actions (
    workflow_id uuid PRIMARY KEY,
    owner_id uuid NOT NULL,
    action_id uuid NOT NULL UNIQUE DEFAULT gen_random_uuid(),
    operation text NOT NULL CHECK (operation='rename_session'),
    arguments jsonb NOT NULL,
    decision text CHECK (decision IN ('approve','reject')),
    decided_by uuid REFERENCES ai_principals,
    decided_at timestamptz,
    comment text,
    request_key text,
    executed_at timestamptz,
    FOREIGN KEY(workflow_id,owner_id) REFERENCES ai_workflows(workflow_id,owner_id) ON DELETE CASCADE,
    UNIQUE(owner_id,decision,request_key)
);
CREATE TABLE ai_workflow_events (
    event_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    workflow_id uuid NOT NULL REFERENCES ai_workflows ON DELETE CASCADE,
    sequence bigserial,
    step text NOT NULL,
    role text NOT NULL,
    outcome text NOT NULL,
    duration_ms integer NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX ai_event_order ON ai_workflow_events(workflow_id,sequence);
