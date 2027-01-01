ALTER TABLE ai_git_repositories ADD COLUMN writes text[] NOT NULL DEFAULT '{}';
CREATE TABLE ai_git_actions (
 action_id uuid PRIMARY KEY, project text NOT NULL, repository_id uuid NOT NULL,
 owner_id uuid NOT NULL REFERENCES ai_principals, skill text NOT NULL,
 request jsonb NOT NULL, snapshot jsonb NOT NULL, digest text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(), expires_at timestamptz NOT NULL DEFAULT now()+interval '5 minutes',
 decided_at timestamptz, approver uuid REFERENCES ai_principals,
 status text NOT NULL DEFAULT 'awaiting_approval' CHECK(status IN
 ('awaiting_approval','rejected','expired','stale','dispatching','uncertain','verified')),
 FOREIGN KEY(project,repository_id) REFERENCES ai_git_repositories(project,repository_id)
);
CREATE UNIQUE INDEX ai_git_dispatch ON ai_git_actions(repository_id)
 WHERE status IN ('dispatching','uncertain');
CREATE INDEX ai_git_action_history ON ai_git_actions(repository_id,owner_id,created_at DESC);
CREATE TABLE ai_git_action_events (
 action_id uuid NOT NULL REFERENCES ai_git_actions, outcome text NOT NULL,
 occurred_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE ai_git_staging (
 repository_id uuid REFERENCES ai_git_repositories, owner_id uuid REFERENCES ai_principals,
 branch text, action_id uuid UNIQUE NOT NULL REFERENCES ai_git_actions,
 PRIMARY KEY(repository_id,owner_id,branch)
);
CREATE TABLE ai_git_requests (
 request_id uuid PRIMARY KEY REFERENCES ai_git_actions, repository_id uuid REFERENCES ai_git_repositories,
 branch text NOT NULL, head text NOT NULL, source text NOT NULL, revision text NOT NULL,
 title text NOT NULL
);
CREATE TABLE ai_git_comments (
 action_id uuid PRIMARY KEY REFERENCES ai_git_actions, request_id uuid REFERENCES ai_git_requests,
 body text NOT NULL
);
