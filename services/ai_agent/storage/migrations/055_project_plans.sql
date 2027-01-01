CREATE TABLE ai_project_plans (
    id uuid PRIMARY KEY,
    owner_id uuid NOT NULL REFERENCES ai_principals,
    project text NOT NULL,
    revision integer NOT NULL,
    spec jsonb NOT NULL,
    digest text NOT NULL,
    preview_key text NOT NULL,
    execute_key text,
    cancel_key text,
    generation integer NOT NULL DEFAULT 0,
    expires timestamptz NOT NULL DEFAULT clock_timestamp()+interval '5 minutes',
    deadline timestamptz,
    UNIQUE(owner_id, project, preview_key),
    UNIQUE(owner_id, project, execute_key),
    UNIQUE(owner_id, project, cancel_key)
);
CREATE TABLE ai_project_tasks (
    plan uuid REFERENCES ai_project_plans NOT NULL,
    role text NOT NULL,
    receipt uuid UNIQUE NOT NULL DEFAULT gen_random_uuid(),
    status text NOT NULL DEFAULT 'queued',
    attempt integer NOT NULL DEFAULT 0 CHECK (attempt BETWEEN 0 AND 2),
    lease timestamptz,
    result_digest text,
    PRIMARY KEY(plan,role)
);
CREATE TABLE ai_project_attempts (
    plan uuid NOT NULL,
    role text NOT NULL,
    attempt integer NOT NULL,
    request_id text NOT NULL,
    generation integer NOT NULL,
    status text NOT NULL DEFAULT 'running',
    usage_id uuid UNIQUE,
    PRIMARY KEY(plan, role, attempt),
    FOREIGN KEY(plan,role) REFERENCES ai_project_tasks
);
