-- Correlation only. Never copy prompts, source text, request bodies or usage rows.
CREATE TABLE ai_web_operations (
 request_id text PRIMARY KEY,
 owner_id uuid NOT NULL REFERENCES ai_principals ON DELETE CASCADE,
 project text NOT NULL, repository_id uuid NOT NULL,
 policy_revision integer NOT NULL, configuration_version text NOT NULL,
 ref text NOT NULL, sha text, skill text NOT NULL, outcome text NOT NULL,
 duration_ms integer NOT NULL, findings integer, run_id uuid,
 workflow_id uuid, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 FOREIGN KEY (project,repository_id) REFERENCES ai_git_repositories(project,repository_id) ON DELETE CASCADE,
 FOREIGN KEY (workflow_id,owner_id) REFERENCES ai_workflows(workflow_id,owner_id) ON DELETE CASCADE
);
CREATE INDEX ai_web_owner ON ai_web_operations(owner_id,project,created_at DESC);
CREATE TABLE ai_worker_polls (
 skill text PRIMARY KEY, checked_at timestamptz NOT NULL
);
