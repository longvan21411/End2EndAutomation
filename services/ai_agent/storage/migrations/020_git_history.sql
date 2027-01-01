CREATE TABLE ai_git_branches (
    repository_id uuid REFERENCES ai_git_repositories ON DELETE CASCADE,
    ref text NOT NULL, kind text NOT NULL CHECK(kind IN ('branch','tag')),
    sha text NOT NULL, annotated boolean, protected boolean,
    observed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(repository_id,ref)
);
CREATE TABLE ai_git_commits (
    repository_id uuid REFERENCES ai_git_repositories ON DELETE CASCADE,
    sha text NOT NULL, parents text[] NOT NULL, author text,
    committed_at timestamptz NOT NULL, summary text,
    observed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(repository_id,sha)
);
