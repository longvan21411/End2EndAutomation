-- Append-only decisions. Purging evidence clears its handle, never promotes an older baseline.
CREATE TABLE ai_ui_visual_baselines (
    owner_id uuid NOT NULL REFERENCES ai_principals ON DELETE CASCADE,
    project text NOT NULL,
    repository_id uuid NOT NULL,
    environment text NOT NULL,
    version integer NOT NULL CHECK(version>0),
    handle uuid REFERENCES ai_ui_screenshots ON DELETE SET NULL,
    digest text NOT NULL,
    revision text NOT NULL,
    decision text NOT NULL CHECK(decision IN ('approve','rollback')),
    reviewer text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(owner_id,project,repository_id,environment,version),
    FOREIGN KEY(project,repository_id) REFERENCES ai_git_repositories(project,repository_id) ON DELETE CASCADE
);
