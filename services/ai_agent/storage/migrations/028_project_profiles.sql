-- Derived observations only. Access always comes from the live project and Git policies.
CREATE TABLE ai_agent_project_profiles (
    project text NOT NULL,
    repository_id uuid NOT NULL,
    owner_id uuid NOT NULL REFERENCES ai_principals ON DELETE CASCADE,
    ref text NOT NULL,
    analyzer text NOT NULL,
    policy_revision integer NOT NULL,
    scope_hash text NOT NULL,
    configuration_version text NOT NULL,
    sha text NOT NULL CHECK (sha ~ '^[a-f0-9]{40}$'),
    profile jsonb NOT NULL,
    captured_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (repository_id, owner_id, ref, analyzer),
    FOREIGN KEY (project, repository_id)
        REFERENCES ai_git_repositories(project, repository_id) ON DELETE CASCADE
);
