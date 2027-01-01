CREATE TABLE ai_project_lessons (
    project text NOT NULL,
    lesson_id uuid NOT NULL,
    configuration text NOT NULL,
    policy_revision integer NOT NULL,
    proposer uuid NOT NULL REFERENCES ai_principals,
    audience text NOT NULL CHECK (audience='repository'),
    pin jsonb NOT NULL,
    applicability text NOT NULL,
    summary text NOT NULL,
    expires_at timestamptz NOT NULL,
    effective_at timestamptz,
    reviewer uuid REFERENCES ai_principals CHECK (reviewer <> proposer),
    version integer NOT NULL DEFAULT 1,
    state text NOT NULL DEFAULT 'pending' CHECK (state IN ('pending','approved','rejected','withdrawn','superseded')),
    supersedes uuid,
    FOREIGN KEY(project,supersedes) REFERENCES ai_project_lessons(project,lesson_id),
    PRIMARY KEY(project, lesson_id),
    CHECK (state <> 'approved' OR (reviewer IS NOT NULL AND effective_at < expires_at AND effective_at IS NOT NULL))
);
CREATE INDEX ai_project_lesson_lookup ON ai_project_lessons
    (project, configuration, applicability, expires_at) WHERE state='approved';

CREATE TABLE ai_project_lesson_history (
    project text NOT NULL,
    lesson_id uuid NOT NULL,
    version integer NOT NULL,
    actor uuid NOT NULL REFERENCES ai_principals,
    operation_key text NOT NULL,
    digest text NOT NULL,
    intent text NOT NULL,
    rationale text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(project, lesson_id, version),
    UNIQUE(project, actor, operation_key),
    FOREIGN KEY(project,lesson_id) REFERENCES ai_project_lessons
);
