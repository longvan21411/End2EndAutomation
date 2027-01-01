CREATE TABLE ai_git_index_jobs (
 job_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 project text NOT NULL, repository_id uuid NOT NULL, revision integer NOT NULL,
 ref text NOT NULL, sha text NOT NULL, actor uuid NOT NULL REFERENCES ai_principals,
 request_id text NOT NULL, parser text NOT NULL, embedding text NOT NULL,
 state text NOT NULL CHECK(state IN ('running','ready','failed','retired')),
 counts jsonb NOT NULL DEFAULT '{}', error text, cleaned boolean NOT NULL DEFAULT false,
 started_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz,
 FOREIGN KEY(project,repository_id) REFERENCES ai_git_repositories(project,repository_id)
);
CREATE UNIQUE INDEX ai_git_active_index ON ai_git_index_jobs(repository_id,ref,state)
 WHERE state IN ('ready','running');
CREATE INDEX ai_git_job_recent ON ai_git_index_jobs(repository_id,revision,started_at DESC);
ALTER TABLE ai_agent_token_usage ADD COLUMN git_job_id uuid REFERENCES ai_git_index_jobs;
CREATE INDEX ai_git_job_usage ON ai_agent_token_usage(git_job_id) WHERE git_job_id IS NOT NULL;

CREATE TABLE ai_git_files (
 file_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 job_id uuid NOT NULL REFERENCES ai_git_index_jobs ON DELETE CASCADE,
 path text NOT NULL, content_hash text NOT NULL, bytes integer NOT NULL,
 language text NOT NULL, parse_mode text NOT NULL, imports text[] NOT NULL,
 UNIQUE(job_id,path)
);
CREATE TABLE ai_git_symbols (
 file_id bigint NOT NULL REFERENCES ai_git_files ON DELETE CASCADE,
 name text NOT NULL, kind text NOT NULL, line_start integer NOT NULL, line_end integer NOT NULL
);
CREATE INDEX ai_git_symbol_lookup ON ai_git_symbols(file_id,name);
CREATE TABLE ai_git_chunks (
 vector_id text PRIMARY KEY, file_id bigint NOT NULL REFERENCES ai_git_files ON DELETE CASCADE,
 ordinal integer NOT NULL, line_start integer NOT NULL, line_end integer NOT NULL,
 content text NOT NULL, UNIQUE(file_id,ordinal)
);
