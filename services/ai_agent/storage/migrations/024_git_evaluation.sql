CREATE TABLE ai_git_evaluation_runs (
 run_id uuid PRIMARY KEY DEFAULT gen_random_uuid(), owner_id uuid NOT NULL REFERENCES ai_principals,
 project text NOT NULL, configuration text NOT NULL, suite text NOT NULL, request_key text NOT NULL,
 baseline uuid REFERENCES ai_git_evaluation_runs, created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(owner_id,project,request_key)
);
CREATE INDEX ai_git_run_latest ON ai_git_evaluation_runs(owner_id,project,created_at DESC);
CREATE TABLE ai_git_evaluations (
 run_id uuid REFERENCES ai_git_evaluation_runs ON DELETE CASCADE, case_id text NOT NULL,
 category text NOT NULL, inputs jsonb NOT NULL, expected jsonb NOT NULL, observed jsonb NOT NULL,
 checks jsonb NOT NULL, duration_ms double precision NOT NULL,
 PRIMARY KEY(run_id,case_id)
);
ALTER TABLE ai_git_lessons ADD COLUMN evaluation_id uuid REFERENCES ai_git_evaluation_runs;
CREATE TABLE ai_git_playground (
 workflow_id uuid PRIMARY KEY REFERENCES ai_workflows ON DELETE CASCADE,
 repository_id uuid REFERENCES ai_git_repositories, revision integer NOT NULL,
 ref text NOT NULL, sha text NOT NULL, skill text NOT NULL, configuration text NOT NULL
);
