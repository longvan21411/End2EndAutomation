-- One attempt per owner-supplied operation key. Only validated, redacted JSON is retained.
CREATE TABLE ai_agent_jobs (
 run_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 project text NOT NULL, repository_id uuid NOT NULL,
 owner_id uuid NOT NULL REFERENCES ai_principals ON DELETE CASCADE,
 skill text NOT NULL, operation_id uuid NOT NULL,
 ref text NOT NULL, sha text NOT NULL CHECK(sha ~ '^[a-f0-9]{40}$'),
 scope_hash text NOT NULL, configuration_version text NOT NULL,
 scenario_digest text NOT NULL, trace_id integer NOT NULL,
 status text NOT NULL DEFAULT 'queued' CHECK(status IN
 ('queued','running','passed','failed','blocked','timed_out','cancelled')),
 attempt integer NOT NULL DEFAULT 0 CHECK(attempt BETWEEN 0 AND 1),
 created_at timestamptz NOT NULL DEFAULT now(),
 lease_until timestamptz, deadline timestamptz NOT NULL DEFAULT now()+interval '5 minutes',
 finished_at timestamptz, cleanup_pending boolean NOT NULL DEFAULT false,
 expires_at timestamptz NOT NULL DEFAULT now()+interval '24 hours',
 artifact jsonb, artifact_digest text,
 UNIQUE(owner_id,project,skill,operation_id),
 FOREIGN KEY(project,repository_id) REFERENCES ai_git_repositories(project,repository_id)
 ON DELETE CASCADE
);
CREATE INDEX ai_agent_jobs_queue ON ai_agent_jobs(status,created_at);
CREATE INDEX ai_agent_jobs_expiry ON ai_agent_jobs(expires_at);
