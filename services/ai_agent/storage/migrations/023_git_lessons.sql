CREATE TABLE ai_git_lessons (
 lesson_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 agent_id text NOT NULL, document_id uuid NOT NULL, revision integer NOT NULL,
 ordinal integer NOT NULL, topic text NOT NULL, audience text NOT NULL,
 version integer NOT NULL, supersedes uuid REFERENCES ai_git_lessons ON DELETE SET NULL,
 author uuid NOT NULL REFERENCES ai_principals, reviewer uuid REFERENCES ai_principals,
 submitted_at timestamptz NOT NULL DEFAULT now(), reviewed_at timestamptz,
 reason text, checks jsonb, digest text NOT NULL,
 state text NOT NULL DEFAULT 'pending' CHECK(state IN
 ('pending','rejected','failed','published','superseded','withdrawn')),
 FOREIGN KEY(agent_id,document_id,revision)
 REFERENCES ai_git_source_reviews ON DELETE CASCADE,
 UNIQUE(agent_id,audience,topic,version),
 UNIQUE(agent_id,document_id,revision,ordinal)
);
CREATE UNIQUE INDEX ai_git_lesson_active ON ai_git_lessons(agent_id,audience,topic)
 WHERE state='published';
CREATE TABLE ai_git_lesson_events (
 lesson_id uuid REFERENCES ai_git_lessons ON DELETE CASCADE,
 actor uuid NOT NULL REFERENCES ai_principals, action text NOT NULL, reason text NOT NULL,
 occurred_at timestamptz NOT NULL DEFAULT now()
);
