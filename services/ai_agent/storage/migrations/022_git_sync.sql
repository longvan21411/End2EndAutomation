CREATE TABLE ai_git_sync_schedules (
 project text NOT NULL, repository_id uuid NOT NULL, ref text NOT NULL,
 revision integer NOT NULL, actor uuid NOT NULL REFERENCES ai_principals,
 minutes integer NOT NULL CHECK(minutes BETWEEN 15 AND 1440),
 failures integer NOT NULL DEFAULT 0, next_run timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(repository_id,ref),
 FOREIGN KEY(project,repository_id) REFERENCES ai_git_repositories(project,repository_id)
);
CREATE INDEX ai_git_due ON ai_git_sync_schedules(next_run);

CREATE TABLE ai_git_sync_jobs (
 sync_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 project text NOT NULL, repository_id uuid NOT NULL, ref text NOT NULL,
 revision integer NOT NULL, actor uuid NOT NULL REFERENCES ai_principals,
 trigger_kind text NOT NULL CHECK(trigger_kind IN ('manual','scheduled')),
 attempt integer NOT NULL, previous_sha text, target_sha text,
 job_id uuid REFERENCES ai_git_index_jobs, cursor_chunks integer NOT NULL DEFAULT 0,
 state text NOT NULL DEFAULT 'running' CHECK(state IN ('running','completed','failed','cancelled')),
 cancel_requested boolean NOT NULL DEFAULT false, error text,
 started_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz,
 lease_until timestamptz NOT NULL DEFAULT now()+interval '3 minutes',
 FOREIGN KEY(project,repository_id) REFERENCES ai_git_repositories(project,repository_id)
);
CREATE UNIQUE INDEX ai_git_sync_active ON ai_git_sync_jobs(repository_id,ref)
 WHERE state='running';
CREATE INDEX ai_git_sync_recent ON ai_git_sync_jobs(repository_id,ref,revision,started_at DESC);
