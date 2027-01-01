-- Retain only reviewed, structured regression evidence beyond job expiry.
CREATE TABLE ai_web_lessons (
 lesson_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 project text NOT NULL, repository_id uuid NOT NULL, ref text NOT NULL, sha text NOT NULL,
 scope_hash text NOT NULL, path text NOT NULL, evidence jsonb NOT NULL,
 run_id uuid NOT NULL UNIQUE, author uuid NOT NULL REFERENCES ai_principals ON DELETE CASCADE,
 submitted_at timestamptz NOT NULL DEFAULT now(), expires_at timestamptz NOT NULL,
 supersedes uuid REFERENCES ai_web_lessons ON DELETE SET NULL,
 state text NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','published','rejected','superseded','withdrawn')),
 CHECK (expires_at > submitted_at),
 FOREIGN KEY(project,repository_id) REFERENCES ai_git_repositories(project,repository_id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX ai_web_current ON ai_web_lessons(repository_id,ref,path) WHERE state='published';
CREATE TABLE ai_web_lesson_events (
 lesson_id uuid NOT NULL REFERENCES ai_web_lessons ON DELETE CASCADE,
 actor uuid NOT NULL REFERENCES ai_principals, action text NOT NULL, reason text NOT NULL,
 occurred_at timestamptz NOT NULL DEFAULT now()
);
