CREATE TABLE ai_ui_project_profiles (
    profile_id text PRIMARY KEY,
    project text NOT NULL,
    repository_id uuid NOT NULL,
    owner_id uuid NOT NULL REFERENCES ai_principals ON DELETE CASCADE,
    profile jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (profile_id, project, owner_id),
    FOREIGN KEY (project, repository_id)
        REFERENCES ai_git_repositories(project, repository_id) ON DELETE CASCADE
);
